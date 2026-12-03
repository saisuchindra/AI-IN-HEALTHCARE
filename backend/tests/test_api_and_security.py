"""API integration, authentication, RLS isolation, training worker, and prediction tests."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from tests.conftest import (
    ADMIN_ID,
    USER_A_ID,
    USER_B_ID,
    FakeSupabaseDB,
    build_synthetic_eeg_csv_bytes,
    make_jwt,
)


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["status"] == "healthy"


def test_authentication_failures(client: TestClient) -> None:
    # Missing token
    assert client.get("/api/datasets").status_code == 401
    # Expired token
    expired = make_jwt(USER_A_ID, expired=True)
    resp = client.get("/api/datasets", headers={"Authorization": f"Bearer {expired}"})
    assert resp.status_code == 401
    # Tampered token
    resp2 = client.get("/api/datasets", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert resp2.status_code == 401


def test_dataset_upload_invalid_files_and_rls_isolation(
    client: TestClient,
    fake_db: FakeSupabaseDB,
) -> None:
    token_a = make_jwt(USER_A_ID)
    token_b = make_jwt(USER_B_ID)

    # Reject invalid extension
    bad_ext = client.post(
        "/api/datasets/upload",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("malware.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_ext.status_code == 422

    # Reject empty file
    empty_resp = client.post(
        "/api/datasets/upload",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert empty_resp.status_code == 422

    # Upload valid dataset as User A
    csv_bytes = build_synthetic_eeg_csv_bytes(n_samples=60)
    up_resp = client.post(
        "/api/datasets/upload",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("seizure_sample.csv", csv_bytes, "text/csv")},
        data={"dataset_name": "User A EEG"},
    )
    assert up_resp.status_code == 201
    dataset_id = up_resp.json()["id"]
    assert up_resp.json()["total_samples"] == 60
    assert up_resp.json()["feature_count"] == 178

    # User B cannot see or delete User A's dataset (RLS enforced)
    b_list = client.get("/api/datasets", headers={"Authorization": f"Bearer {token_b}"})
    assert b_list.status_code == 200
    assert b_list.json() == []

    b_get = client.get(
        f"/api/datasets/{dataset_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert b_get.status_code == 404

    b_del = client.delete(
        f"/api/datasets/{dataset_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert b_del.status_code == 404


def test_prediction_without_trained_model_returns_409(client: TestClient) -> None:
    token_a = make_jwt(USER_A_ID)
    resp = client.post(
        "/api/predictions/single",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"signal": [0.1] * 178},
    )
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "MODEL_NOT_TRAINED"


def test_end_to_end_training_and_prediction_flow(
    client: TestClient,
    fake_db: FakeSupabaseDB,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token_a = make_jwt(USER_A_ID)
    token_b = make_jwt(USER_B_ID)

    # 1. Upload dataset
    csv_bytes = build_synthetic_eeg_csv_bytes(n_samples=80)
    up_resp = client.post(
        "/api/datasets/upload",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("train.csv", csv_bytes, "text/csv")},
    )
    assert up_resp.status_code == 201
    dataset_id = up_resp.json()["id"]

    # 2. Preprocessing endpoint
    prep_resp = client.post(
        f"/api/preprocessing/{dataset_id}",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"classification_mode": "binary"},
    )
    assert prep_resp.status_code == 200
    assert prep_resp.json()["feature_count"] == 178

    # 3. Execute Celery task synchronously inside test when .delay() is called
    from app.workers import tasks as tasks_mod

    def _sync_delay(**kwargs):
        tasks_mod.run_lstm_training_task(**kwargs)
        return SimpleNamespace(id="sync-task-id")

    monkeypatch.setattr(tasks_mod.run_lstm_training_task, "delay", _sync_delay)

    train_resp = client.post(
        "/api/training/start",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "dataset_id": dataset_id,
            "model_name": "test-lstm",
            "classification_mode": "binary",
            "epochs": 2,
            "batch_size": 16,
            "lstm_units_1": 16,
            "lstm_units_2": 8,
            "dense_units": 8,
        },
    )
    assert train_resp.status_code == 202
    job_id = train_resp.json()["id"]

    job_resp = client.get(
        f"/api/training/jobs/{job_id}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert job_resp.status_code == 200
    assert job_resp.json()["status"] == "completed"
    assert job_resp.json()["progress"] == 100.0

    # 4. Check registered model & metrics
    models_resp = client.get("/api/models", headers={"Authorization": f"Bearer {token_a}"})
    assert models_resp.status_code == 200
    assert len(models_resp.json()) == 1
    model_id = models_resp.json()[0]["id"]

    metrics_resp = client.get(
        f"/api/models/{model_id}/metrics",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert metrics_resp.status_code == 200
    assert "accuracy" in metrics_resp.json()["evaluation_metrics"]

    # 5. Single prediction using trained model
    pred_resp = client.post(
        "/api/predictions/single",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"signal": [120.0] * 178},
    )
    assert pred_resp.status_code == 200
    pred_body = pred_resp.json()
    assert pred_body["success"] is True
    assert pred_body["prediction_type"] == "classification"
    assert "experimental" in pred_body["disclaimer"].lower()
    assert 0.0 <= pred_body["probability"] <= 1.0

    # 6. CSV batch prediction upload
    batch_resp = client.post(
        "/api/predictions/upload",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("batch.csv", csv_bytes, "text/csv")},
    )
    assert batch_resp.status_code == 200
    assert batch_resp.json()["total_samples"] == 80

    # 7. User A sees history; User B cannot see User A's predictions
    hist_a = client.get("/api/predictions/history", headers={"Authorization": f"Bearer {token_a}"})
    assert hist_a.status_code == 200
    assert len(hist_a.json()) >= 2

    hist_b = client.get("/api/predictions/history", headers={"Authorization": f"Bearer {token_b}"})
    assert hist_b.status_code == 200
    assert hist_b.json() == []


def test_training_failure_records_failed_status(
    fake_db: FakeSupabaseDB,
) -> None:
    from app.core.exceptions import StorageError
    from app.workers.tasks import run_lstm_training_task

    job_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
    fake_db.tables["training_jobs"].append(
        {
            "id": job_id,
            "user_id": USER_A_ID,
            "dataset_id": "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
            "status": "queued",
            "model_type": "lstm",
            "classification_mode": "binary",
            "epochs": 2,
            "batch_size": 16,
            "progress": 0.0,
            "logs": [],
        }
    )

    with pytest.raises(StorageError):
        run_lstm_training_task(
            job_id=job_id,
            user_id=USER_A_ID,
            dataset_storage_path="nonexistent/path.csv",
            dataset_format="csv",
            config_payload={"epochs": 2, "batch_size": 16},
        )

    job = fake_db.tables["training_jobs"][0]
    assert job["status"] == "failed"
    assert job["error_message"] is not None


def test_admin_authorization(client: TestClient, fake_db: FakeSupabaseDB) -> None:
    user_token = make_jwt(USER_A_ID)
    admin_token = make_jwt(ADMIN_ID)

    # Regular user is denied with 403
    for path in (
        "/api/admin/dashboard",
        "/api/admin/datasets",
        "/api/admin/training-jobs",
        "/api/admin/models",
    ):
        resp = client.get(path, headers={"Authorization": f"Bearer {user_token}"})
        assert resp.status_code == 403

    # Admin user succeeds
    dash = client.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {admin_token}"})
    assert dash.status_code == 200
    assert dash.json()["success"] is True


def test_admin_token_issuance_requires_valid_secret(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.config import get_settings

    monkeypatch.setenv("ADMIN_ACCESS_KEY", "verified-admin-key-123")
    get_settings.cache_clear()

    # Requesting admin without secret must return 403
    no_secret = client.post(
        "/api/auth/token",
        json={"email": "attacker@example.com", "role": "admin"},
    )
    assert no_secret.status_code == 403

    # Requesting admin with wrong secret must return 403
    wrong_secret = client.post(
        "/api/auth/token",
        json={"email": "attacker@example.com", "role": "admin", "admin_secret": "wrong"},
    )
    assert wrong_secret.status_code == 403

    # Requesting admin with valid secret succeeds
    ok = client.post(
        "/api/auth/token",
        json={
            "email": "admin@example.com",
            "role": "admin",
            "admin_secret": "verified-admin-key-123",
        },
    )
    assert ok.status_code == 200
    assert ok.json()["user"]["role"] == "admin"


def test_register_local_dataset_blocks_path_traversal(client: TestClient) -> None:
    user_token = make_jwt(USER_A_ID)
    resp = client.post(
        "/api/datasets/register",
        headers={"Authorization": f"Bearer {user_token}"},
        json={"dataset_name": "leak", "file_path": "../../.env.local"},
    )
    assert resp.status_code == 422
