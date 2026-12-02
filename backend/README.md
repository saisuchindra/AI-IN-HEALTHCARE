# AI-Based Seizure Prediction Using EEG Signals and LSTM Networks (Backend)

Production-structured FastAPI + TensorFlow/Keras + Celery + Supabase backend for EEG seizure classification.

> **Experimental Disclaimer:** This is an experimental educational EEG classification system, **not** a medical diagnostic or clinical warning device. The UCI/Kaggle Epileptic Seizure Recognition dataset consists of segmented 1-second (178-sample) EEG windows and does not provide continuous preictal recordings or prospective forecasting horizons. Model outputs and confidence scores represent statistical window classification, not the probability of a future seizure.

---

## 1. Architecture & Stack

- **API Framework:** FastAPI, Uvicorn, Pydantic v2, SlowAPI (rate limiting)
- **Deep Learning & EEG:** TensorFlow / Keras (2-layer LSTM), Scikit-learn, NumPy, Pandas, SciPy, Matplotlib, Joblib, MNE (EDF support)
- **Database, Storage & Auth:** Supabase PostgreSQL (with RLS), Supabase Storage, Supabase Auth (JWT)
- **Background Training Worker:** Celery + Redis

---

## 2. Supabase Setup

1. Create a Supabase project at [supabase.com](https://supabase.com).
2. Open the **SQL Editor** in your Supabase dashboard and run the migrations in order:
   - `app/database/migrations/001_initial_schema.sql`
   - `app/database/migrations/002_rls_policies.sql`
3. From **Project Settings -> API**, copy:
   - `SUPABASE_URL`
   - `SUPABASE_ANON_KEY`
   - `SUPABASE_SERVICE_ROLE_KEY` (keep strictly server-side; never expose to frontend)
   - `SUPABASE_JWT_SECRET` (under JWT Settings)
4. Verify the private storage bucket `eeg-datasets` was created by `002_rls_policies.sql`.

---

## 3. Installation & Configuration

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
# Edit .env with your Supabase and Redis credentials
```

---

## 4. Running the Backend & Background Worker

Start Redis (must be running for Celery):
```bash
redis-server
```

Start the Celery training worker:
```bash
cd backend
celery -A app.workers.tasks.celery_app worker --loglevel=info --pool=solo
```
*(Use `--pool=solo` on Windows; omit `--pool=solo` on Linux/macOS.)*

Start the FastAPI server:
```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Interactive OpenAPI / Swagger documentation is available at:
- `http://localhost:8000/docs`
- `http://localhost:8000/redoc`

---

## 5. Local CLI Training (Optional)

You can also train and evaluate directly on the Kaggle CSV:
```bash
cd backend
python scripts/train_local.py --csv "../archive/Epileptic Seizure Recognition.csv" --mode binary --epochs 15
```

---

## 6. Running Automated Tests

```bash
cd backend
pytest -v
```

---

## 7. API Endpoints Summary

- `GET /api/health` — Service health & readiness
- `POST /api/datasets/upload` — Upload & validate CSV/EDF EEG dataset
- `GET /api/datasets` — List user's datasets
- `GET /api/datasets/{dataset_id}` — Get dataset metadata
- `DELETE /api/datasets/{dataset_id}` — Delete dataset
- `POST /api/datasets/{dataset_id}/validate` — Re-validate with optional column mapping
- `POST /api/preprocessing/{dataset_id}` — Run leakage-free preprocessing & split diagnostics
- `POST /api/training/start` — Enqueue background LSTM training job
- `GET /api/training/jobs` — List user's training jobs
- `GET /api/training/jobs/{job_id}` — Get training job status, progress & logs
- `POST /api/training/jobs/{job_id}/cancel` — Cancel a queued/running job
- `GET /api/models` — List user's trained models
- `GET /api/models/{model_id}` — Get model metadata
- `GET /api/models/{model_id}/metrics` — Get test-set evaluation metrics & disclaimer
- `POST /api/predictions/single` — Classify a 178-value EEG window
- `POST /api/predictions/upload` — Classify a CSV batch of 178-value EEG windows
- `GET /api/predictions/history` — Get user's prediction history
- `GET /api/predictions/{prediction_id}` — Get single prediction record
- `GET /api/admin/dashboard`, `/datasets`, `/training-jobs`, `/models` — Admin-only monitoring
