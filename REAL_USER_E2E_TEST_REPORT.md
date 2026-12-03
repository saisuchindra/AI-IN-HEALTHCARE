# Real-User End-to-End Test Report

**Live Application:** https://ai-in-healthcare-sepia.vercel.app  
**Backend API:** https://neuroseize-backend.onrender.com  
**Database:** Neon PostgreSQL (`neondb`, `production` branch)  
**Test Tool:** Playwright `1.65.3` + Chromium `159.0.8154.6` (Desktop `1440×900` & Mobile `390×844`)  
**Test Date:** 2026-12-03 / 2026-12-04  

---

## 1. Test Execution Matrix

| Test ID | User Role | Workflow | Action | Expected Result | Actual Result | Status | Evidence |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `E2E-01` | Normal User | Dashboard Overview | Open `/` at `1440×900` and wait for Neon telemetry | Real KPIs (`11,500`, `96.61%`, `91.30%`) and charts render | Loaded in `3.68s`; KPIs=True; charts=3 (see `BUG-02` for loss curve) | **PASS** | `01_dashboard_desktop.png` |
| `E2E-02` | Normal User | Auth & Session Persistence | Open `/settings`, verify `system-researcher`, reload | Session persists across reload | `system-researcher` (`user`) persisted after reload | **PASS** | Verified on `/settings` |
| `E2E-03` | Normal User | Invalid Admin Key Rejection | Submit wrong admin key on `/settings` | Backend rejects with `HTTP 403` | Displayed `"Valid administrator access key is required to obtain an admin session."` | **PASS** | `403` on `/api/auth/token` |
| `E2E-04` | Normal User | EEG Signal Analysis | Filter Class `1` waveform & click **Run LSTM Classification** | 178-step waveform renders & classifies | Waveform rendered + classified in `2.89s` | **PASS** | `02_eeg_analysis_desktop.png` |
| `E2E-05` | Normal User | Dataset Management | Click **Preprocess**; upload invalid `.txt` file | Preprocess split shown; `.txt` rejected | Preprocess banner shown; `.txt` rejected (`422 Unsupported file type`) | **PASS** | `03_datasets_desktop.png` |
| `E2E-06` | Normal User | Model Training UI | Open `/training` and inspect form & job table | Form renders with dataset & LSTM config | Rendered cleanly (skipped 30-epoch job per non-destructive rules) | **PASS** | Verified on `/training` |
| `E2E-07` | Normal User | Model Performance | Open `/performance` and inspect metrics & CM | Metrics & `1802/420` CM match Neon | Confusion matrix `1802`/`420` & metrics rendered | **PASS** | `04_performance_desktop.png` |
| `E2E-08` | Normal User | Single & Batch Predictions | Load Class `1`, Class `2`, and upload 2-row CSV | Real LSTM predictions succeed & persist | Class `1`, Class `2`, and 2-row batch predictions succeeded | **PASS** | `05_predictions_desktop.png` |
| `E2E-09` | Normal User | Prediction History | Open `/history` and verify TanStack table | Persisted predictions load with pagination | Loaded persisted records in TanStack table | **PASS** | `06_history_desktop.png` |
| `E2E-10` | Normal User | Admin Route Protection (RBAC) | Navigate to `/admin` as `user` | Backend returns `HTTP 403`; UI blocks | Displayed `Administrator Authorization Required` (`HTTP 403`) | **PASS** | `07_admin_403_desktop.png` |
| `E2E-11` | Normal User | Mobile Responsiveness (`390×844`) | Test `/`, drawer, `/eeg-analysis`, `/datasets`, `/predictions`, `/history`, `/admin` | Zero horizontal overflow & drawer works | `overflows={'home': False, 'eeg': False, 'datasets': False, 'predictions': False, 'history': False, 'admin': False}` | **PASS** | `08_mobile_dashboard.png`, `09_mobile_drawer.png`, `10_mobile_eeg.png` |
| `E2E-12` | Normal User | Expired/Invalid Token Recovery | Inject invalid JWT in `localStorage` & reload `/` | App clears invalid JWT and re-authenticates | Recovered cleanly and loaded `11,500` samples | **PASS** | Verified token recovery |
| `E2E-13` | First-Time User | Cold-Start Auth (`Render` asleep) | Open `/` while Render Free backend is asleep | Session initializes after backend wakes | `POST /api/auth/token` timed out on first 20s cold-start attempt (`BUG-01`) | **FAIL** | `task-710` / `task-714` |
| `E2E-14` | Admin | Valid Admin Login & Admin Pages | Log in with `ADMIN_ACCESS_KEY` on live Render | Admin dashboard/tables load | `ADMIN_ACCESS_KEY` is not yet configured on Render (`BLOCKED`) | **BLOCKED** | Requires Render env var |

---

## 2. Screenshots Captured

All screenshots were captured directly from `https://ai-in-healthcare-sepia.vercel.app` via Playwright Chromium in:
`C:\Users\suchindra\.gemini\antigravity\brain\6f30a48e-6c18-4f8a-8092-6c96a60317aa\scratch\screenshots\`
- `01_dashboard_desktop.png` (`1440×900` Overview)
- `02_eeg_analysis_desktop.png` (`1440×900` EEG Signal Analysis)
- `03_datasets_desktop.png` (`1440×900` Dataset Management)
- `04_performance_desktop.png` (`1440×900` Model Performance)
- `05_predictions_desktop.png` (`1440×900` Prediction Analysis)
- `06_history_desktop.png` (`1440×900` Prediction History)
- `07_admin_403_desktop.png` (`1440×900` Admin RBAC Guard)
- `08_mobile_dashboard.png` (`390×844` Mobile Overview)
- `09_mobile_drawer.png` (`390×844` Mobile Navigation Drawer)
- `10_mobile_eeg.png` (`390×844` Mobile EEG Analysis)

---

## 3. Reproducible Bugs & Observations

1. **`BUG-01` (Medium — Cold-Start Auth Timeout):**
   - **Description:** When Render Free tier is asleep (>20s cold start), `POST /api/auth/token` timed out at `20s` with `retries: 0`, leaving the UI in `Connecting / guest` state.
   - **Fix Applied Locally:** Updated `issueToken` in `frontend/src/lib/api.ts` to `timeoutMs: 45000, retries: 2` (awaiting push/redeploy).
2. **`BUG-02` (Low — Training History Empty on Render):**
   - **Description:** `01_dashboard_desktop.png` and `08_mobile_dashboard.png` showed `"No training history available"` in the **LSTM Training & Validation Loss** card because `GET /api/models/{model_id}/artifacts` in `backend/app/api/routes/models.py` reads `Path(model["storage_path"])` (which stores the Windows path in Neon) without the cross-OS `settings.artifacts_path / "models" / model_id` fallback used by `PredictionService`.
   - **Recommended Fix:** Add the same cross-OS fallback to `get_model_artifacts` in `backend/app/api/routes/models.py`.

---

## 4. API & Browser Error Log

- **Console Errors (`3`):** All 3 were expected HTTP error responses from intentional negative tests:
  1. `403` on `POST /api/auth/token` (`E2E-03` invalid admin key)
  2. `422` on `POST /api/datasets/upload` (`E2E-05` invalid `.txt` upload)
  3. `403` on `GET /api/admin/dashboard` (`E2E-10` normal user RBAC check)
- **Zero unexpected JS runtime exceptions or unhandled React errors.**

---

## 5. Database, Worker & Model Execution Verification

- **Neon Database Persistence:** Verified `public.neon_predictions` increased to **`32` rows** after running real single (`Class 1`, `Class 2`) and 2-row batch predictions through the live Vercel UI.
- **Model Execution:** Real Keras `v1.0.1` inference executed on Render for EEG Analysis (`E2E-04`), Single Predictions, and Batch CSV (`E2E-08`).
- **Celery Worker:** Not running on Render Free tier (live async training job execution blocked on paid Render worker tier).

---

## 6. Completion Summary & Recommendation

- **E2E Execution Rate:** **12 / 14** tests passed (`85.7%`), **1 failed** (`E2E-13` cold-start timeout, fixed locally in `api.ts`), **1 blocked** (`E2E-14` valid admin login pending `ADMIN_ACCESS_KEY` on Render).
- **Final Production-Readiness Recommendation:** **CONDITIONAL GO** once:
  1. `ADMIN_ACCESS_KEY` is added in Render Dashboard (`neuroseize-backend`).
  2. The `api.ts` cold-start retry fix and `models.py` `/artifacts` cross-OS fallback are pushed and deployed.
  3. Persistent storage (S3/Neon Object Storage) is configured for user-uploaded datasets and newly trained models.
