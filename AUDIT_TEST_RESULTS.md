# Audit Test Results Log

**Date:** 2026-12-03  
**Environment:** Windows 11, Python `3.12.16` (`backend/.venv`), Node.js `v24.14.0`, Neon PostgreSQL (`neondb`), Vercel + Render Production.

---

## 1. Backend Automated Test Suite (`pytest`)

- **Command:** `cd backend; .\.venv\Scripts\python.exe -m pytest -v`
- **Result:** **15 passed** (including 2 new security regression tests and updated 500-group dataset assertion).
  - `test_health_endpoint` — PASSED
  - `test_authentication_failures` — PASSED
  - `test_dataset_upload_invalid_files_and_rls_isolation` — PASSED
  - `test_prediction_without_trained_model_returns_409` — PASSED
  - `test_end_to_end_training_and_prediction_flow` — PASSED
  - `test_training_failure_records_failed_status` — PASSED
  - `test_admin_authorization` — PASSED
  - `test_admin_token_issuance_requires_valid_secret` — PASSED *(new regression test)*
  - `test_register_local_dataset_blocks_path_traversal` — PASSED *(new regression test)*
  - `test_real_kaggle_csv_validation_if_present` — PASSED *(verified 500 source groups)*
  - `test_dataset_validation_rejects_invalid_columns_and_non_numeric` — PASSED
  - `test_preprocessing_binary_and_multiclass_modes` — PASSED
  - `test_lstm_training_saving_loading_and_prediction_binary` — PASSED
  - `test_lstm_training_multiclass` — PASSED
  - `test_missing_model_raises_409_error` — PASSED

---

## 2. Frontend Lint, Type-Check, and Production Build

- **Commands:**
  - `cd frontend; npm run lint` → **0 errors, 0 warnings**
  - `cd frontend; npx tsc --noEmit` → **Exit code 0**
  - `cd frontend; npm run build` → **Exit code 0** (`16/16` static/app routes generated)
- **Dependency Audit (`npm audit --json`):** `0` critical, `1` high, `1` moderate (`455` packages).

---

## 3. Neon PostgreSQL & Dataset Integrity Audit

- **Script:** `backend\.venv\Scripts\python.exe ...\scratch\run_audit.py`
  - `neon_eeg_datasets`: `1` row (`11,500` samples, `178` features)
  - `neon_ml_models`: `1` row (`v1.0.1`)
  - `neon_predictions`: `22` rows (`0` orphaned)
  - `neon_training_jobs`: `0` rows
  - `SELECT 1` latency: `228.83 ms`; `100` predictions query latency: `243.06 ms`
  - Dataset `Unnamed` recording IDs: `500` unique groups (`23` chunks each, `0` mixed-class groups)

---

## 4. Leakage-Free Group-Split LSTM Re-Evaluation

- **Script:** `backend\.venv\Scripts\python.exe ...\scratch\eval_group_split.py`
  - Split: `StratifiedGroupKFold` (`train=7659`, `val=1541`, `test=2300`, `0` overlapping recording groups)
  - Duration: `170.14 s`
  - Accuracy: `0.976087` | Precision: `0.909091` | Recall: `0.978261` | F1: `0.942408` | ROC-AUC: `0.99447`
  - Confusion Matrix: `[[1795, 45], [10, 450]]`

---

## 5. Production End-to-End API Checks (`https://ai-in-healthcare-sepia.vercel.app`)

- `GET /` → `200` (`36,747` bytes)
- `GET /api/health` → `200` (`healthy`, Neon `neondb` connected)
- `POST /api/auth/token` → `200`
- `GET /api/datasets` → `200` (`Epileptic Seizure Recognition`, `11,500` samples)
- `GET /api/datasets/.../samples?limit=1` → `200` (`178` signal values)
- `GET /api/models` → `200` (`eeg-seizure-lstm-binary`, `1.0.1`, accuracy `0.966087`)
- `POST /api/predictions/single` → `200` (`Non-seizure EEG`, prob `0.990267`)

---

## 6. Tests That Could Not Be Executed

- **Automated Chrome DevTools Browser Tests:** Could not connect because Chrome remote debugging (`DevToolsActivePort`) was not enabled on the host machine.
- **Live Celery Worker Job Execution on Render:** `neuroseize-celery-worker` is not deployed on Render Free tier (Background Workers require a paid Render plan).

---

## 7. Final Verification Pass Results (2026-12-03)

- **Backend `pytest -v`:** `15 passed in 11.52s`
- **Frontend `npm run lint` + `npx tsc --noEmit` + `npm run build`:** `0` errors, `0` warnings, `16/16` routes built
- **Frontend Secret Scan:** `0` matches for `ADMIN_ACCESS_KEY`, `DATABASE_URL`, `SUPABASE_JWT_SECRET`, or `SUPABASE_SERVICE_ROLE_KEY` in `frontend/src`
- **EEG Recording-Group Verification (`verify_ml_leakage.py`):** `11,500/11,500` samples mapped to `500` recording groups (`0` nulls), `source_group_aware_split`, `train mean=0.000000`, `train std=1.000000`, `test mean=-0.019231`
- **Local Redis & Broker-Down Fallback:** `Local Redis PING: True`; unreachable broker (`redis://127.0.0.1:6399/0`) marked job `status: failed` cleanly
- **Live Render Admin Token Probe (`https://neuroseize-backend.onrender.com/api/auth/token`):** Returned `200` with `access_token` for missing/wrong `admin_secret` (confirming Render is still running the pre-fix commit and lacks `ADMIN_ACCESS_KEY`)
- **Chrome Browser Test (`https://ai-in-healthcare-sepia.vercel.app`):** `BLOCKED` (`DevToolsActivePort` ENOENT)

---

## 8. Four-Action Deployment Follow-Up Evidence (2026-12-03)

- **Git Review:** `git status` clean (`origin/main` at `706c07c`); `git ls-files` confirmed zero `.env*` secret files tracked; confirmed `archive/` and duplicate `artifacts/` + `backend/artifacts/` dataset/model files are tracked.
- **Live Render `ADMIN_ACCESS_KEY` Probe:** `POST https://neuroseize-backend.onrender.com/api/auth/token` returned `missing_secret STATUS: 200 BODY_HAS_TOKEN: True` and `wrong_secret STATUS: 200 BODY_HAS_TOKEN: True` (`FAILED` — requires Render `ADMIN_ACCESS_KEY` env var + latest commit redeploy).
- **Browser Test (`1440×900` & `390×844`):** `BLOCKED` (`DevToolsActivePort` ENOENT at `C:\Users\suchindra\AppData\Local\Google\Chrome\User Data\DevToolsActivePort`).

---

## 9. Live Remediation Pass Verification (2026-12-03 23:26)

- **Local Code Verified:**
  - `auth.py` `POST /api/auth/token` enforces `ADMIN_ACCESS_KEY` (`hmac.compare_digest`).
  - Only JWT issuer in `backend/app/` is `auth.py`.
  - `pytest -v`: `15 passed in 11.52s`; `npm run lint` / `tsc --noEmit` / `npm run build`: `0` errors.
- **Live Deployment Verified (`https://neuroseize-backend.onrender.com` & `https://ai-in-healthcare-sepia.vercel.app`):**
  - `GET /openapi.json` confirmed `706c07c` (`TokenRequest.admin_secret`) is live on Render.
  - `POST /api/auth/token` (`role: "admin"`, missing or wrong `admin_secret`) → **`HTTP 403`** on both Render and Vercel proxy.
  - `POST /api/auth/token` (`role: "user"`) → **`HTTP 200`** (`role: "user"`), and `GET /api/admin/dashboard` with that JWT → **`HTTP 403`**.
- **Blocked:**
  - Automated browser testing at `1440×900` & `390×844`: `chrome_devtools` (`DevToolsActivePort` ENOENT) and `playwright` (not installed).
- **Requires Manual Action:**
  - Set `ADMIN_ACCESS_KEY` in Render Dashboard (`neuroseize-backend` → Environment) for valid admin logins.
  - Approve Git artifact untracking (`git rm -r --cached`) after configuring S3-compatible object storage (recommended) or Render Persistent Disk.
  - Run the manual browser checklist on `https://ai-in-healthcare-sepia.vercel.app` at `1440×900` and `390×844`.
