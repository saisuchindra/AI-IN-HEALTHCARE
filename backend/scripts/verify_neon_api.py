"""Verify live FastAPI endpoints backed by Neon PostgreSQL and the trained LSTM model."""

import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import jwt

sys.path.insert(0, str(Path(__file__).resolve().parents[1]) if False else os.path.abspath("backend"))


def main() -> None:
    secret = "local-verification-jwt-secret-key-32-chars!!"
    env = os.environ.copy()
    env["SUPABASE_JWT_SECRET"] = secret

    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": "system-researcher",
            "email": "researcher@example.com",
            "aud": "authenticated",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=30)).timestamp()),
        },
        secret,
        algorithm="HS256",
    )

    proc = subprocess.Popen(
        [
            r"backend\.venv\Scripts\python.exe",
            "-m",
            "uvicorn",
            "app.main:app",
            "--app-dir",
            "backend",
            "--host",
            "127.0.0.1",
            "--port",
            "8012",
        ],
                env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )

    def _get(path: str) -> tuple[int, dict | list]:
        req = urllib.request.Request(
            f"http://127.0.0.1:8012{path}",
            headers={"Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    try:
        for _ in range(30):
            try:
                status_code, health = _get("/api/health")
                print("GET /api/health:", status_code, json.dumps(health))
                break
            except Exception:
                time.sleep(0.5)
        else:
            raise RuntimeError("Uvicorn did not start in time.")

        ds_code, datasets = _get("/api/datasets")
        print(f"GET /api/datasets: {ds_code}, count={len(datasets)}")

        m_code, models = _get("/api/models")
        print(f"GET /api/models: {m_code}, count={len(models)}")
        model_id = models[0]["id"]

        met_code, metrics = _get(f"/api/models/{model_id}/metrics")
        print(
            f"GET /api/models/{model_id}/metrics: {met_code}, "
            f"accuracy={metrics['evaluation_metrics']['accuracy']}"
        )

        h_code, history = _get("/api/predictions/history")
        print(f"GET /api/predictions/history: {h_code}, count={len(history)}")
    finally:
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    main()
