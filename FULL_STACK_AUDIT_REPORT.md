# Full-Stack Technical & Security Audit Report

**Project:** AI-Based Seizure Prediction Using EEG Signals and LSTM Networks (`NeuroSeize AI`)  
**Audit Date:** 2026-12-03  
**Scope:** Next.js 15 Frontend (`frontend/`), FastAPI Backend (`backend/`), Neon Lakebase PostgreSQL (`neondb`), TensorFlow/Keras LSTM Pipeline, Celery/Redis Worker, Vercel & Render Deployment Configurations.

> **Scientific & Clinical Disclaimer:** This platform performs **EEG seizure classification** on segmented 178-point (1-second) EEG windows from the UCI/Kaggle Epileptic Seizure Recognition dataset. It does **not** perform prospective preictal seizure forecasting or clinical diagnosis, and model confidence scores must not be interpreted as the probability of a future seizure.

---

## 1. Executive Summary

- **Overall Status:** **Conditionally Production-Ready for Experimental Research** (after Critical/High fixes applied during this audit).
- **Live Cloud Stack Verified:**
  - Frontend: Vercel (`https://ai-in-healthcare-sepia.vercel.app`) proxying `/api/*` via `BACKEND_URL`.
  - Backend: Render Docker Web Service (`https://neuroseize-backend.onrender.com`).
  - Database: Neon PostgreSQL (`neondb`, `production` branch) with `1` registered dataset (`11,500` samples), `1` active LSTM model (`v1.0.1`), and `22` persisted predictions.
- **Key Audit Discoveries & Fixes Applied:**
  1. **Critical:** `POST /api/auth/token` previously allowed unauthenticated callers to mint `role: "admin"` JWTs. Fixed by requiring `ADMIN_ACCESS_KEY` (constant-time `hmac.compare_digest` check) and updating the frontend role switcher/admin UI.
  2. **High (ML Data Leakage):** `_extract_source_group` in `preprocessing_service.py` missed `115` of `11,500` rows (5 of 500 Bonn recordings with 2-part IDs such as `X8.V14`), causing silent fallback to `stratified_random_split`. Fixed regex to extract all `500` recording groups and re-evaluated with leakage-free `StratifiedGroupKFold` (`97.61%` accuracy, `97.83%` recall, `99.45%` ROC-AUC).
  3. **High (Path Traversal):** `POST /api/datasets/register` accepted arbitrary `file_path` strings. Restricted `file_path` to resolved paths inside `archive/` or `artifacts/`.
  4. **High (Background Worker):** `tasks.py` and `TrainingService.start_training` previously lacked Neon PostgreSQL support when `use_neon_db` was active. Wired Neon support and graceful broker-failure handling.
  5. **Low:** Removed unused `CartesianGrid` ESLint warning in `frontend/src/app/predictions/page.tsx`.

---

## 2. Project Architecture

```text
Browser / User
   │  HTTPS
   ▼
Vercel (Next.js 15 App Router — frontend/)
   │  /api/:path* rewrite -> BACKEND_URL
   ▼
Render Docker Web Service (FastAPI + TensorFlow — backend/)
   ├──► Neon PostgreSQL (neondb, pooled DATABASE_URL + direct DATABASE_URL_UNPOOLED)
   ├──► Local/Container Artifact Storage (backend/artifacts/datasets & models)
   └──► Render Key Value (Redis) ──► Celery Worker (backend/Dockerfile.worker, paid plan required)
```

- **Frontend:** Next.js `15.5.29`, React `19`, TypeScript, Tailwind CSS v4, Recharts, TanStack Table v8, Framer Motion, React Hook Form + Zod, Lucide React.
- **Backend:** Python `3.12.16`, FastAPI, Uvicorn, Pydantic v2, `psycopg` 3.3.9 + `psycopg-pool` 3.3.3, SlowAPI, PyJWT, TensorFlow `2.19.1`, Scikit-learn `1.9.1`, Pandas, NumPy, SciPy, Matplotlib, MNE, Celery `5.7.0`.
- **Supabase Leftover Audit:** Supabase packages remain in `backend/app/core/supabase.py` and `backend/tests/conftest.py` as a dual-mode fallback when `SUPABASE_URL` is set, while Neon Lakebase Postgres is active whenever `DATABASE_URL` is configured without `SUPABASE_URL`. Zero Supabase credentials are exposed or active in `frontend/` or `.env.local`.

---

## 3. Frontend Audit

- **Routes Verified (12/12):** `/`, `/eeg-analysis`, `/datasets`, `/training`, `/performance`, `/predictions`, `/history`, `/settings`, `/admin`, `/admin/datasets`, `/admin/models`, `/admin/users`.
- **Data Integrity:** All KPIs, EEG waveforms, model metrics, training histories, and prediction tables fetch real data from FastAPI; zero hardcoded mock data or synthetic waveforms.
- **TypeScript & Linting:** `npx tsc --noEmit` (0 errors) and `npm run lint` (0 errors, 0 warnings after fix).
- **Browser Testing Limitation:** Automated Chrome DevTools browser attachment could not run in this environment because Chrome remote debugging (`DevToolsActivePort`) was unavailable; HTTP 200 SSR/route checks and production API proxy checks passed.

---

## 4. Backend Audit

- **Architecture:** Clean separation across `api/routes/`, `services/`, `ml/`, `core/`, `schemas/`, `workers/`, and `utils/`.
- **Rate Limiting & CORS:** SlowAPI middleware active; CORS restricts origins to configured `CORS_ORIGINS` and `Authorization`/`Content-Type` headers.
- **Error Handling:** Global `AppError` and unhandled exception handlers return structured JSON without stack traces or secret leakage.

---

## 5. API Endpoint Inventory

| Method | Route | Auth | Role | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/health` | Public | Any | Service & Neon Postgres health check |
| `POST` | `/api/auth/token` | Public / Key | User / Admin | Issue HS256 JWT (Admin requires `ADMIN_ACCESS_KEY`) |
| `GET` | `/api/auth/me` | Bearer JWT | Any | Current authenticated user profile |
| `POST` | `/api/datasets/upload` | Bearer JWT | Owner | Upload & validate CSV/EDF dataset |
| `POST` | `/api/datasets/register` | Bearer JWT | Owner | Register local CSV/EDF inside `archive/` or `artifacts/` |
| `GET` | `/api/datasets` | Bearer JWT | Owner | List user datasets |
| `GET` | `/api/datasets/{id}` | Bearer JWT | Owner | Get dataset metadata |
| `GET` | `/api/datasets/{id}/samples` | Bearer JWT | Owner | Fetch real 178-point EEG windows |
| `POST` | `/api/datasets/{id}/validate` | Bearer JWT | Owner | Re-validate dataset |
| `DELETE` | `/api/datasets/{id}` | Bearer JWT | Owner | Delete dataset |
| `POST` | `/api/preprocessing/{id}` | Bearer JWT | Owner | Run preprocessing & split diagnostics |
| `POST` | `/api/training/start` | Bearer JWT | Owner | Queue background LSTM training job |
| `GET` | `/api/training/jobs` | Bearer JWT | Owner | List user training jobs |
| `GET` | `/api/training/jobs/{id}` | Bearer JWT | Owner | Get training job status & logs |
| `POST` | `/api/training/jobs/{id}/cancel` | Bearer JWT | Owner | Cancel queued/running training job |
| `GET` | `/api/models` | Bearer JWT | Owner | List trained ML models |
| `GET` | `/api/models/{id}` | Bearer JWT | Owner | Get model metadata |
| `GET` | `/api/models/{id}/metrics` | Bearer JWT | Owner | Get test-set metrics & disclaimer |
| `GET` | `/api/models/{id}/artifacts` | Bearer JWT | Owner | Get training history & model config |
| `POST` | `/api/predictions/single` | Bearer JWT | Owner | Classify single 178-point EEG window |
| `POST` | `/api/predictions/upload`, `/batch` | Bearer JWT | Owner | Batch CSV EEG classification |
| `GET` | `/api/predictions/history` | Bearer JWT | Owner | List user prediction history |
| `GET` | `/api/predictions/{id}` | Bearer JWT | Owner | Get single prediction record |
| `GET` | `/api/admin/dashboard` | Bearer JWT | Admin | System-wide aggregate counts |
| `GET` | `/api/admin/datasets` | Bearer JWT | Admin | All dataset metadata |
| `GET` | `/api/admin/training-jobs` | Bearer JWT | Admin | All training jobs |
| `GET` | `/api/admin/models` | Bearer JWT | Admin | All trained models |

---

## 6. Neon Database Audit

- **Tables Audited (`public` schema):**
  - `neon_eeg_datasets`: `1` row, PK + `idx_neon_datasets_user_id`.
  - `neon_ml_models`: `1` row, PK + `idx_neon_models_user_id` + `idx_neon_ml_models_dataset_id` (FK to `neon_eeg_datasets`).
  - `neon_predictions`: `22` rows, PK + `idx_neon_predictions_user_id` + `idx_neon_predictions_model_id` (FK to `neon_ml_models` and `neon_eeg_datasets`).
  - `neon_training_jobs`: `0` rows, PK + `idx_neon_training_jobs_user_id` (FK to `neon_eeg_datasets`).
- **Integrity:** `0` orphaned predictions; no raw 178-point EEG arrays or `.keras` model binaries stored in PostgreSQL.
- **Connection Pooling:** Uses `psycopg_pool.ConnectionPool` (`min_size=1`, `max_size=5`) on pooled `DATABASE_URL`, and direct `DATABASE_URL_UNPOOLED` for migrations.

---

## 7. Authentication & Authorization Audit

- HS256 JWT verification via `PyJWT` with 12-hour expiration (`exp` / `iat` / `aud="authenticated"`).
- User isolation enforced via `WHERE user_id = %s` in Neon queries and RLS policies in Supabase migrations.
- Admin routes enforced by `require_admin` dependency (`HTTP 403` verified for non-admin users).
- **Fixed:** Admin token issuance now requires `ADMIN_ACCESS_KEY`.

---

## 8. EEG Dataset Pipeline Audit

- **Inspected File:** `archive/Epileptic Seizure Recognition.csv` (`7,623,837` bytes, `11,500` rows × `180` columns: `Unnamed`, `X1`–`X178`, `y`).
- **Quality Checks:** `0` missing values, `0` duplicate rows, `0` invalid numeric values, balanced 5-class distribution (`2,300` each for classes `1`–`5`).
- **Preprocessing Parity:** `StandardScaler` is fit strictly on `X_train` and saved to `scaler.joblib` for identical scaling at inference time.

---

## 9. LSTM Model Audit

- **Verified Architecture (`lstm_model.py`):** `Input(178, 1) -> LSTM(64, return_sequences=True) -> Dropout(0.3) -> LSTM(32) -> Dropout(0.3) -> Dense(32, relu) -> Dense(1, sigmoid)`.
- **Recording-Group Leakage Investigation:**
  - Inspected all `11,500` `Unnamed` IDs: `500` unique recording groups (`23` chunks each, `0` mixed-label groups).
  - Existing Neon model `v1.0.1` (`stratified_random_split`): Accuracy `96.61%`, Precision `91.70%`, Recall `91.30%`, F1 `91.50%`, ROC-AUC `99.00%`, CM `[[1802, 38], [40, 420]]`.
  - **New Leakage-Free Evaluation (`StratifiedGroupKFold`, 0 overlapping recordings):** Accuracy `97.61%`, Precision `90.91%`, Recall `97.83%`, F1 `94.24%`, ROC-AUC `99.45%`, CM `[[1795, 45], [10, 450]]`, FPR `2.45%`, FNR `2.17%` (training time `170.14s`).

---

## 10. Prediction Pipeline Audit

- Loads `model.keras`, `scaler.joblib`, `label_encoder.joblib`, and `model_config.json` via thread-safe `ModelCache`.
- Missing artifacts return `HTTP 409` (`MODEL_NOT_TRAINED`).
- Both single-window and batch CSV endpoints return real Keras probabilities and persist records to `neon_predictions` with the experimental research disclaimer.

---

## 11. Background Worker Audit

- Celery + Redis (`backend/app/workers/tasks.py`) handles async training, epoch progress updates, and model registration.
- **Limitation:** On Render Free tier, `neuroseize-celery-worker` is not deployed (Render Background Workers require a paid plan). `TrainingService.start_training` now marks jobs `failed` with a clear message if no Redis broker is reachable.

---

## 12. Security Audit

- **Dependency Audit (`npm audit`):** `0` critical, `1` high, `1` moderate across `455` packages (`audit_npm.json` cleaned).
- **SQL Injection:** All Neon queries use parameterized `%s` placeholders via `psycopg`.
- **Path Traversal / Uploads:** Filenames sanitized via `sanitize_filename`, extensions restricted to `.csv`/`.edf`, size capped at `50 MB`; local registration restricted to `archive/` and `artifacts/`.

---

## 13. Performance Audit (Measured)

- **Neon Ping (`SELECT 1`):** `228.83 ms` (cross-region Windows → US-East Neon).
- **Neon Query (`100` predictions):** `243.06 ms`.
- **Group-Split LSTM Training (`11,500` samples):** `170.14 s` on CPU.
- **Frontend Bundle:** Shared First Load JS `206 kB`; largest route (`/`) `354 kB` First Load JS.

---

## 14. Automated Testing Results

- **Backend (`pytest -v`):** `15 passed` (including new regression tests for admin token secret enforcement, path traversal blocking, and 500-group detection).
- **Frontend (`npm run lint`, `npx tsc --noEmit`, `npm run build`):** All passed with `0` errors and `0` warnings.
- **Production E2E (`https://ai-in-healthcare-sepia.vercel.app`):** Verified `GET /`, `GET /api/health`, `POST /api/auth/token`, `GET /api/datasets`, `GET /api/datasets/.../samples`, `GET /api/models`, and `POST /api/predictions/single` (`200 OK`).

---

## 15. Deployment Readiness

- Frontend (`Vercel`) and Backend (`Render Docker`) are deployed and connected via `BACKEND_URL`.
- **Persistence Caveat:** On Render Free tier, newly uploaded datasets or newly trained models written to `/app/artifacts` are ephemeral across container restarts unless backed by a Render Persistent Disk or S3-compatible object storage (e.g., Neon Object Storage).

---

## 16. Issues Discovered & 17. Fixes Implemented

| ID | Severity | Description | Affected File / Endpoint | Fix Applied / Status |
| :--- | :--- | :--- | :--- | :--- |
| `SEC-01` | **Critical** | Unauthenticated `POST /api/auth/token` could mint `role: "admin"` JWTs | `backend/app/api/routes/auth.py`, `config.py`, frontend auth UI | **Fixed:** Enforced `ADMIN_ACCESS_KEY` via `hmac.compare_digest` + regression test |
| `ML-01` | **High** | `_extract_source_group` missed `115` rows (`X8.V14`, etc.), falling back to random split | `backend/app/services/preprocessing_service.py` | **Fixed:** Updated regex to extract all `500` groups + regression test |
| `SEC-02` | **High** | `POST /api/datasets/register` lacked directory containment check | `backend/app/services/dataset_service.py` | **Fixed:** Restricted `file_path` to `archive/` and `artifacts/` + regression test |
| `WRK-01` | **High** | `tasks.py` & `start_training` lacked Neon Postgres support | `backend/app/workers/tasks.py`, `training_service.py` | **Fixed:** Added Neon DB updates & graceful broker failure handling |
| `FE-01` | **Low** | Unused `CartesianGrid` import warning | `frontend/src/app/predictions/page.tsx` | **Fixed:** Removed unused import |
| `OPS-01` | **Medium** | Render Free tier container filesystem is ephemeral for new uploads/models | `render.yaml` | **Open (Recommendation):** Attach Render Disk or Neon Object Storage |
| `QA-01` | **Low** | Chrome DevTools remote debugging unavailable for automated browser test | Environment | **Open (Limitation):** Verify manually in Chrome |

---

## 18. Remaining Issues & 19. Recommended Improvements

1. Set `ADMIN_ACCESS_KEY` in Render `neuroseize-backend` environment variables so Admin login works in production.
2. Attach a Render Persistent Disk (`/app/artifacts`) or enable Neon Object Storage for persistent user uploads and newly trained models.
3. Deploy `neuroseize-celery-worker` on a paid Render plan if remote async training jobs are needed in production.

---

## 20. Final Production Readiness Assessment

- **Experimental Research Deployment:** **READY** (live on Vercel + Render + Neon, 15/15 backend tests passing, 0 lint/type errors, Critical/High security & ML leakage issues fixed).
- **Clinical / Diagnostic Use:** **NOT READY / NOT INTENDED** (benchmark dataset lacks continuous preictal recordings and clinical validation).

---

## 21. Final Production Readiness Verification Matrix

| Area | Status | Evidence |
| :--- | :--- | :--- |
| **Admin security** | **FAILED** | Local `pytest` (`test_admin_token_issuance_requires_valid_secret`) passed and `frontend/src` has 0 secret leaks, **but** live `https://neuroseize-backend.onrender.com/api/auth/token` still returned `200` with `access_token` on missing/wrong `admin_secret` because the fix has not been pushed/redeployed to Render and `ADMIN_ACCESS_KEY` is not yet set on Render. |
| **Persistent storage** | **PARTIALLY VERIFIED** | Pre-trained `v1.0.1` model and dataset exist in `backend/artifacts/` with cross-OS fallback paths, **but** Render Free tier `/app/artifacts` is ephemeral across restarts without a Render Persistent Disk or object storage. |
| **Neon database** | **VERIFIED** | `neondb` (`production`) live with `1` dataset (`11,500` samples), `1` model (`v1.0.1`), `22` predictions, `0` orphaned rows; `SELECT 1` `228.83 ms`, `100` predictions `243.06 ms`. |
| **Celery worker** | **PARTIALLY VERIFIED** | `run_lstm_training_task` verified synchronously in `pytest` and unreachable-broker fallback (`status: failed`) verified, **but** a live standalone Celery worker is not running on Render Free tier. |
| **Redis** | **PARTIALLY VERIFIED** | Local Redis `PING` returned `True` (`localhost:6379`) and unreachable-broker handling (`redis://127.0.0.1:6399/0`) verified; Render Key Value `neuroseize-redis` was not directly probed. |
| **EEG leakage prevention** | **VERIFIED** | `verify_ml_leakage.py` verified `11,500/11,500` samples mapped to `500` recording groups (`0` nulls), `source_group_aware_split`, `leakage_warning: None`, and train-only `StandardScaler` (`train mean=0.0`, `std=1.0`, `test mean=-0.019231`). |
| **LSTM evaluation** | **VERIFIED** | Leakage-free `StratifiedGroupKFold` evaluation completed (`170.14s`): Accuracy `97.61%`, Precision `90.91%`, Recall `97.83%`, F1 `94.24%`, ROC-AUC `99.45%`, Confusion Matrix `[[1795, 45], [10, 450]]`. |
| **Frontend browser testing** | **BLOCKED** | `chrome_devtools` could not attach (`DevToolsActivePort` missing at `C:\Users\suchindra\AppData\Local\Google\Chrome\User Data\DevToolsActivePort`). |
| **Backend API testing** | **VERIFIED** | `pytest -v`: `15 passed in 11.52s`; live Vercel→Render→Neon E2E API checks returned `200`. |
| **Mobile responsiveness** | **BLOCKED** | Blocked by the same Chrome DevTools connection error; mobile drawer/tables verified in code and build only. |
| **Production build** | **VERIFIED** | `npm run lint` (`0` errors, `0` warnings), `npx tsc --noEmit` (`0` errors), `npm run build` (`16/16` routes). |
| **Deployment readiness** | **PARTIALLY VERIFIED** | Vercel (`https://ai-in-healthcare-sepia.vercel.app`) and Render (`https://neuroseize-backend.onrender.com`) are live, **but** production is not signed off until the security/leakage commits are pushed and `ADMIN_ACCESS_KEY` is configured on Render. |

### Production-Readiness Decision
**CONDITIONAL NO-GO FOR LIVE PRODUCTION SIGN-OFF** until the remaining manual actions below are completed (local codebase is verified and ready).

### Remaining Manual Actions
1. **Push latest commits to GitHub** (`git add . && git commit -m "Enforce ADMIN_ACCESS_KEY, leakage-free group split, path safety, and audit reports" && git push`) so Render & Vercel deploy the audited code.
2. **Set `ADMIN_ACCESS_KEY` in Render** (`neuroseize-backend` → Environment → add `ADMIN_ACCESS_KEY` with a strong secret) and re-test `POST https://neuroseize-backend.onrender.com/api/auth/token` with `role: "admin"` (expect `HTTP 403` without the key).
3. **Configure Persistent Storage** (attach a Render Persistent Disk at `/app/artifacts` or wire Neon Object Storage) if users will upload new datasets or train new models in production.
4. **Enable Chrome Remote Debugging (`chrome://inspect/#remote-debugging`)** or manually test `https://ai-in-healthcare-sepia.vercel.app` across desktop and mobile (`390×844`) viewports.

---

## 22. Four-Action Deployment Follow-Up (2026-12-03)

### Action 1: Git Review (Secrets, Datasets & Model Artifacts)
- **Completed:** Audited `git status`, `git log -n 3`, `.gitignore`, and `git ls-files`.
- **Tested:** Verified `.env.local`, `.neon`, `.vercel`, `backend/.env`, `backend/.venv/`, and `frontend/.next/` are ignored and **not** tracked in Git. Identified tracked dataset/model binaries (`archive/Epileptic Seizure Recognition.csv`, duplicate `artifacts/` and `backend/artifacts/` copies including `model.keras`, `best_checkpoint.keras`, `scaler.joblib`, `label_encoder.joblib`).
- **Requires Manual Action:** Confirm whether to remove duplicate `artifacts/` / `backend/artifacts/` binaries from Git tracking (`git rm -r --cached artifacts backend/artifacts`) once persistent storage is mounted on Render.
- **Evidence:** `git status` clean (`origin/main` at `706c07c`); `git ls-files` returned zero `.env*` secret files.

### Action 2: `ADMIN_ACCESS_KEY` on Render (`neuroseize-backend`)
- **Completed:** Confirmed local backend (`auth.py`, `config.py`) enforces `ADMIN_ACCESS_KEY` via `hmac.compare_digest` and frontend has zero exposed secrets.
- **Tested:** Probed live `https://neuroseize-backend.onrender.com/api/auth/token` with missing and wrong `admin_secret`.
- **Evidence (Failure on Live Render):** Both `missing_secret` and `wrong_secret` returned `HTTP 200` with `access_token`, proving Render is still running pre-fix code or lacks `ADMIN_ACCESS_KEY`.
- **Requires Manual Action:**
  1. In **Render Dashboard → `neuroseize-backend` → Environment**, add `ADMIN_ACCESS_KEY` (32+ char random secret) and click **Save Changes**.
  2. Trigger **Manual Deploy → Deploy latest commit** (ensure `706c07c` or newer is live).
  3. Re-verify `POST https://neuroseize-backend.onrender.com/api/auth/token` with `role: "admin"` returns `HTTP 403` without the key and `HTTP 200` with the key.

### Action 3: Persistent Storage for `/app/artifacts`
- **Completed:** Audited all upload and model artifact paths:
  - `LOCAL_ARTIFACTS_DIR` (`backend/app/config.py`) → `/app/artifacts` in `render.yaml` & `docker-compose.yml`
  - Dataset uploads → `{artifacts_path}/datasets/{user_id}/{uuid}_{filename}` (`dataset_service.py`)
  - Trained models → `{artifacts_path}/models/{model_id}/` (`tasks.py`, `prediction_service.py`)
  - Temp files → `TEMP_DIR` (`./tmp_uploads`, cleaned up after validation)
- **Requires Manual Action & Migration Plan:**
  1. Render Free tier (`plan: free` in `render.yaml`) does **not** support Render Persistent Disks (`disk:` requires `plan: starter` or higher) or S3-backed storage out of the box.
  2. Upgrade `neuroseize-backend` to `plan: starter` and add a Render Disk (`mountPath: /app/artifacts`, `sizeGB: 1`), OR wire S3-compatible object storage (e.g., Neon Object Storage).
  3. Seed `/app/artifacts/datasets/epileptic_seizure_recognition.csv` and `/app/artifacts/models/67726c1e-ad0e-49b2-a08c-8abab31106d7/` into the mounted volume on first boot.
  4. Verify persistence by uploading a CSV, restarting `neuroseize-backend`, and confirming `GET /api/datasets/{id}/samples` and `POST /api/predictions/single` still succeed.

### Action 4: Browser Testing (`1440×900` & `390×844` on `https://ai-in-healthcare-sepia.vercel.app`)
- **Completed:** Invoked Chrome DevTools browser verification for `1440×900` desktop and `390×844` mobile viewports across all 12 routes.
- **Tested / Evidence (`BLOCKED`):** `chrome_devtools` failed to attach: `Could not find DevToolsActivePort for chrome at C:\Users\suchindra\AppData\Local\Google\Chrome\User Data\DevToolsActivePort (ENOENT)`.
- **Requires Manual Action:** Enable Chrome remote debugging (`chrome://inspect/#remote-debugging`) and re-run, or manually test `https://ai-in-healthcare-sepia.vercel.app` in Chrome DevTools at `1440×900` and `390×844`.

---

## 23. Live Deployment Remediation Pass (2026-12-03)

### Task 1: Admin Security (Live Render `706c07c` Verified)
- **Live Code Confirmed:** `GET https://neuroseize-backend.onrender.com/openapi.json` confirmed `TokenRequest` includes `admin_secret` (commit `706c07c` is live on Render).
- **No Alternate Admin Token Issuer:** `Select-String` across `backend/app/**/*.py` confirmed `auth.py` (`POST /api/auth/token`) is the only JWT issuer and `security.py` reads `app_role` solely from signed HS256 JWTs.
- **Live Verification Results (`VERIFIED` for rejection & user RBAC):**
  - `POST https://neuroseize-backend.onrender.com/api/auth/token` (`role: "admin"`, no `admin_secret`) → **`HTTP 403`**
  - `POST https://neuroseize-backend.onrender.com/api/auth/token` (`role: "admin"`, wrong `admin_secret`) → **`HTTP 403`**
  - `POST https://ai-in-healthcare-sepia.vercel.app/api/auth/token` (`role: "admin"`, wrong `admin_secret`) → **`HTTP 403`**
  - `POST https://neuroseize-backend.onrender.com/api/auth/token` (`role: "user"`) → **`HTTP 200`**, and `GET /api/admin/dashboard` with that user JWT → **`HTTP 403`**.
- **Remaining Manual Action (for Valid Admin Login):**
  1. Go to **Render Dashboard → `neuroseize-backend` → Environment → Add Environment Variable**.
  2. Set `ADMIN_ACCESS_KEY` to a 32+ character random secret and click **Save Changes** (Render will auto-restart with the env var active).
  3. Test `POST https://neuroseize-backend.onrender.com/api/auth/token` with your `ADMIN_ACCESS_KEY` to confirm `HTTP 200` and `role: "admin"`.

### Task 2: Git Artifact Cleanup Plan (No Files Deleted)
- **Inventory of Tracked Dataset & Model Files:**
  - **Original source dataset (KEEP):** `archive/Epileptic Seizure Recognition.csv`
  - **Duplicate dataset copies (CANDIDATES TO UNTRACK):**
    - `artifacts/datasets/epileptic_seizure_recognition.csv`
    - `backend/artifacts/epileptic_seizure_recognition.csv`
    - `backend/artifacts/datasets/epileptic_seizure_recognition.csv`
  - **Current active model `v1.0.1` (`67726c1e-ad0e-49b2-a08c-8abab31106d7`):**
    - Required files: `model.keras`, `scaler.joblib`, `label_encoder.joblib`, `model_config.json`, `training_history.json`, `evaluation_metrics.json` (plus PNG plots).
    - **Duplicate copy (UNTRACK):** `artifacts/models/67726c1e-ad0e-49b2-a08c-8abab31106d7/` (exact duplicate of `backend/artifacts/models/67726c1e-ad0e-49b2-a08c-8abab31106d7/`).
    - **Redundant checkpoint (UNTRACK after persistent storage is ready):** `best_checkpoint.keras` (final `restore_best_weights=True` weights are already saved in `model.keras`).
- **Safe Cleanup Plan (Run ONLY after Persistent Storage is mounted and you approve):**
  1. Add `artifacts/`, `backend/artifacts/datasets/`, `backend/artifacts/models/`, and `*.keras` / `*.joblib` (for runtime artifacts) to `.gitignore`.
  2. Untrack duplicates from Git index without deleting local files:
     `git rm -r --cached artifacts backend/artifacts/epileptic_seizure_recognition.csv`
  3. Commit and push only after persistent storage holds the seeded dataset and `v1.0.1` model.

### Task 3: Persistent Storage Architecture & Migration Plan
- **Comparison:**
  - **Render Persistent Disk (`/app/artifacts`):** Simple POSIX filesystem (`storage_path` works unchanged), low latency for `model.keras` loading, **but** attaches to only *one* web service (cannot be shared simultaneously with a separate `neuroseize-celery-worker` container on Render).
  - **S3-Compatible Object Storage (e.g., Neon Object Storage / AWS S3 / Cloudflare R2):** Shared across both `neuroseize-backend` (FastAPI) and `neuroseize-celery-worker` (Celery), survives container rebuilds/horizontal scaling, and keeps Git completely free of binaries. **Recommended** for the FastAPI + Celery + Neon architecture.
- **Paths Requiring Persistence:**
  - `LOCAL_ARTIFACTS_DIR` (`/app/artifacts`)
  - Datasets: `{artifacts_path}/datasets/{user_id}/{uuid}_{filename}`
  - Models: `{artifacts_path}/models/{model_id}/` (`model.keras`, `scaler.joblib`, `label_encoder.joblib`, `model_config.json`, `training_history.json`, `evaluation_metrics.json`, PNG plots)
- **Migration Plan (Zero Data Loss):**
  1. Provision S3-compatible bucket (or Render Persistent Disk if staying single-container without Celery worker).
  2. Upload `archive/Epileptic Seizure Recognition.csv` and `backend/artifacts/models/67726c1e-ad0e-49b2-a08c-8abab31106d7/` (`model.keras`, `scaler.joblib`, `label_encoder.joblib`, `model_config.json`, `training_history.json`, `evaluation_metrics.json`, plots) to the persistent store.
  3. Update `neon_eeg_datasets.storage_path` and `neon_ml_models.storage_path` (or use `StorageService` key prefix) after verifying checksums.
  4. Verify upload → restart → `GET /api/datasets/{id}/samples` → `POST /api/predictions/single`.

### Task 4: Browser Testing Status & Manual Checklist
- **Automation Check:** Neither `chrome_devtools` (`DevToolsActivePort` ENOENT) nor `playwright` (not installed in `backend/.venv` or global PATH) is available in this environment. Status: **`BLOCKED` (Automation Unavailable)**.
- **Manual Browser Test Checklist (`https://ai-in-healthcare-sepia.vercel.app` at `1440×900` & `390×844`):**
  1. **Overview (`/`):** Confirm 6 KPI cards (`11,500` EEG samples, `96.61%` accuracy), real EEG waveform, class distribution, and loss curve render with 0 console errors.
  2. **EEG Analysis (`/eeg-analysis`):** Switch class filters (`1–5`), step Prev/Next windows, drag Brush zoom, click **Run LSTM Classification**, verify toast & result.
  3. **Datasets (`/datasets`):** Search/filter, click **Validate** & **Preprocess**, test upload modal & delete confirmation modal (cancel without deleting).
  4. **Training (`/training`):** Verify dataset selector, mode selector, Zod validation, and job history table.
  5. **Performance (`/performance`):** Verify metrics cards, 2×2 confusion matrix, loss & accuracy curves.
  6. **Predictions (`/predictions`) & History (`/history`):** Load Class 1 sample, inspect signal preview, run real LSTM prediction, verify new row appears in `/history` TanStack table with sorting/pagination.
  7. **Admin (`/admin`, `/admin/datasets`, `/admin/models`, `/admin/users`):** Confirm `403` guard as Researcher, then authenticate with `ADMIN_ACCESS_KEY` in `/settings` and verify admin tables load.
  8. **Mobile (`390×844`):** Confirm zero horizontal scroll (`document.documentElement.scrollWidth <= 390`), hamburger drawer opens/closes cleanly, and tables scroll horizontally inside their containers.
