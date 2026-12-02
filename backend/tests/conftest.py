"""Shared pytest fixtures, JWT helpers, and RLS-enforcing Supabase test double."""

import io
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import jwt
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

# Configure test environment before importing app modules
os.environ.setdefault("SUPABASE_URL", "https://test-project.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
os.environ.setdefault("SUPABASE_JWT_SECRET", "super-secret-test-jwt-key-32-chars!!")
os.environ.setdefault("SUPABASE_STORAGE_BUCKET", "eeg-datasets")

from app.config import get_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.ml.predict import model_cache  # noqa: E402


USER_A_ID = "11111111-1111-1111-1111-111111111111"
USER_B_ID = "22222222-2222-2222-2222-222222222222"
ADMIN_ID = "99999999-9999-9999-9999-999999999999"


def make_jwt(user_id: str, email: str = "user@example.com", expired: bool = False) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(hours=1)
    payload = {
        "sub": user_id,
        "email": email,
        "aud": "authenticated",
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")


class _FakeResult:
    def __init__(self, data: Any, count: int | None = None) -> None:
        self.data = data
        self.count = count


class FakeQueryBuilder:
    """In-memory PostgREST query builder that enforces Supabase RLS when user-scoped."""

    def __init__(self, db: "FakeSupabaseDB", table: str, actor_id: str | None, is_admin_client: bool) -> None:
        self.db = db
        self.table_name = table
        self.actor_id = actor_id
        self.is_admin_client = is_admin_client
        self._op = "select"
        self._payload: Any = None
        self._filters: list[tuple[str, Any]] = []
        self._single = False
        self._order_col: str | None = None
        self._order_desc = False
        self._limit: int | None = None
        self._count_exact = False

    def select(self, _cols: str = "*", count: str | None = None) -> "FakeQueryBuilder":
        self._op = "select"
        self._count_exact = count == "exact"
        return self

    def insert(self, payload: dict[str, Any] | list[dict[str, Any]]) -> "FakeQueryBuilder":
        self._op = "insert"
        self._payload = payload
        return self

    def update(self, payload: dict[str, Any]) -> "FakeQueryBuilder":
        self._op = "update"
        self._payload = payload
        return self

    def delete(self) -> "FakeQueryBuilder":
        self._op = "delete"
        return self

    def eq(self, col: str, val: Any) -> "FakeQueryBuilder":
        self._filters.append((col, val))
        return self

    def maybe_single(self) -> "FakeQueryBuilder":
        self._single = True
        return self

    def order(self, col: str, desc: bool = False) -> "FakeQueryBuilder":
        self._order_col = col
        self._order_desc = desc
        return self

    def limit(self, n: int) -> "FakeQueryBuilder":
        self._limit = n
        return self

    def _is_actor_admin(self) -> bool:
        if self.is_admin_client:
            return True
        for row in self.db.tables["profiles"]:
            if row["id"] == self.actor_id and row.get("role") == "admin":
                return True
        return False

    def _rls_visible(self, row: dict[str, Any]) -> bool:
        if self.is_admin_client:
            return True
        if self.table_name == "profiles":
            return row.get("id") == self.actor_id or self._is_actor_admin()
        if self.table_name in ("eeg_datasets", "training_jobs", "ml_models", "audit_logs"):
            return row.get("user_id") == self.actor_id or self._is_actor_admin()
        if self.table_name == "predictions":
            return row.get("user_id") == self.actor_id
        return False

    def execute(self) -> _FakeResult:
        rows = self.db.tables[self.table_name]

        if self._op == "insert":
            items = self._payload if isinstance(self._payload, list) else [self._payload]
            inserted = []
            for item in items:
                row = dict(item)
                row.setdefault("id", str(uuid.uuid4()))
                row.setdefault("created_at", datetime.now(timezone.utc).isoformat())
                if not self.is_admin_client and row.get("user_id") != self.actor_id:
                    raise PermissionError("RLS violation on insert")
                rows.append(row)
                inserted.append(dict(row))
            return _FakeResult(inserted)

        def matches(row: dict[str, Any]) -> bool:
            if not self._rls_visible(row):
                return False
            return all(row.get(c) == v for c, v in self._filters)

        if self._op == "select":
            matched = [dict(r) for r in rows if matches(r)]
            if self._order_col:
                matched.sort(key=lambda r: str(r.get(self._order_col, "")), reverse=self._order_desc)
            if self._limit is not None:
                matched = matched[: self._limit]
            if self._single:
                return _FakeResult(matched[0] if matched else None)
            return _FakeResult(matched, count=len(matched) if self._count_exact else None)

        if self._op == "update":
            updated = []
            for r in rows:
                if matches(r):
                    if not self.is_admin_client and r.get("user_id") != self.actor_id:
                        raise PermissionError("RLS violation on update")
                    r.update(self._payload)
                    updated.append(dict(r))
            return _FakeResult(updated)

        if self._op == "delete":
            kept = []
            deleted = []
            for r in rows:
                if matches(r):
                    if not self.is_admin_client and r.get("user_id") != self.actor_id:
                        raise PermissionError("RLS violation on delete")
                    deleted.append(dict(r))
                else:
                    kept.append(r)
            self.db.tables[self.table_name] = kept
            return _FakeResult(deleted)

        return _FakeResult([])


class FakeStorageBucket:
    def __init__(self, store: dict[str, bytes]) -> None:
        self.store = store

    def upload(self, path: str, file: bytes, file_options: dict | None = None) -> dict:
        self.store[path] = file
        return {"path": path}

    def download(self, path: str) -> bytes:
        if path not in self.store:
            raise FileNotFoundError(path)
        return self.store[path]

    def remove(self, paths: list[str]) -> list:
        for p in paths:
            self.store.pop(p, None)
        return []


class FakeStorageClient:
    def __init__(self, store: dict[str, bytes]) -> None:
        self.store = store

    def from_(self, _bucket: str) -> FakeStorageBucket:
        return FakeStorageBucket(self.store)


class FakePostgrest:
    def __init__(self, client: "FakeSupabaseClient") -> None:
        self.client = client

    def auth(self, token: str) -> None:
        payload = jwt.decode(
            token,
            get_settings().SUPABASE_JWT_SECRET,
            algorithms=["HS256"],
            audience="authenticated",
        )
        self.client.actor_id = str(payload["sub"])


class FakeSupabaseClient:
    def __init__(self, db: "FakeSupabaseDB", is_admin_client: bool = False) -> None:
        self.db = db
        self.is_admin_client = is_admin_client
        self.actor_id: str | None = None
        self.postgrest = FakePostgrest(self)
        self.storage = FakeStorageClient(db.storage_files)

    def table(self, name: str) -> FakeQueryBuilder:
        return FakeQueryBuilder(self.db, name, self.actor_id, self.is_admin_client)


class FakeSupabaseDB:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "profiles": [
                {"id": USER_A_ID, "full_name": "User A", "role": "user"},
                {"id": USER_B_ID, "full_name": "User B", "role": "user"},
                {"id": ADMIN_ID, "full_name": "Admin User", "role": "admin"},
            ],
            "eeg_datasets": [],
            "training_jobs": [],
            "ml_models": [],
            "predictions": [],
            "audit_logs": [],
        }
        self.storage_files: dict[str, bytes] = {}


@pytest.fixture()
def fake_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeSupabaseDB:
    db = FakeSupabaseDB()
    model_cache.clear()

    # Isolate local artifact and temp dirs per test
    monkeypatch.setenv("LOCAL_ARTIFACTS_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("TEMP_DIR", str(tmp_path / "tmp"))
    get_settings.cache_clear()

    def _admin_factory() -> FakeSupabaseClient:
        return FakeSupabaseClient(db, is_admin_client=True)

    def _user_factory(access_token: str) -> FakeSupabaseClient:
        c = FakeSupabaseClient(db, is_admin_client=False)
        c.postgrest.auth(access_token)
        return c

    import app.core.security as sec_mod
    import app.core.supabase as supa_mod
    import app.services.dataset_service as ds_mod
    import app.services.prediction_service as pred_mod
    import app.services.storage_service as stor_mod
    import app.services.training_service as tr_mod
    import app.api.routes.admin as admin_mod
    import app.workers.tasks as tasks_mod

    for mod in (supa_mod, stor_mod, tasks_mod, admin_mod):
        if hasattr(mod, "get_supabase_admin_client"):
            monkeypatch.setattr(mod, "get_supabase_admin_client", _admin_factory)

    for mod in (supa_mod, sec_mod, ds_mod, tr_mod, pred_mod):
        if hasattr(mod, "get_supabase_user_client"):
            monkeypatch.setattr(mod, "get_supabase_user_client", _user_factory)

    return db


@pytest.fixture()
def client(fake_db: FakeSupabaseDB) -> TestClient:
    app = create_app()
    return TestClient(app)


def build_synthetic_eeg_csv_bytes(n_samples: int = 80, seed: int = 42) -> bytes:
    """Create a valid 178-feature EEG CSV matching Kaggle/UCI structure."""
    rng = np.random.default_rng(seed)
    rows: dict[str, Any] = {
        "Unnamed": [f"X{(i % 23) + 1}.V1.{100 + (i // 4)}" for i in range(n_samples)]
    }
    for feat_idx in range(1, 179):
        rows[f"X{feat_idx}"] = rng.normal(loc=0.0, scale=50.0, size=n_samples).round(2)
    # 5 classes (1..5), with class 1 having distinct amplitude shift
    labels = np.array([(i % 5) + 1 for i in range(n_samples)])
    for i in range(n_samples):
        if labels[i] == 1:
            for feat_idx in range(1, 179):
                rows[f"X{feat_idx}"][i] += 120.0
    rows["y"] = labels
    df = pd.DataFrame(rows)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode("utf-8")
