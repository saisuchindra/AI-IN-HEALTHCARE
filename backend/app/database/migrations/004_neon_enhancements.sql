-- 004_neon_enhancements.sql
-- Safe additive migration linking models to datasets, adding actual_class to predictions,
-- and adding neon_training_jobs for FastAPI training job tracking.

ALTER TABLE public.neon_eeg_datasets
    ADD COLUMN IF NOT EXISTS validation_summary JSONB;

ALTER TABLE public.neon_ml_models
    ADD COLUMN IF NOT EXISTS dataset_id UUID REFERENCES public.neon_eeg_datasets(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS model_architecture JSONB,
    ADD COLUMN IF NOT EXISTS training_samples INTEGER,
    ADD COLUMN IF NOT EXISTS validation_samples INTEGER,
    ADD COLUMN IF NOT EXISTS test_samples INTEGER;

ALTER TABLE public.neon_predictions
    ADD COLUMN IF NOT EXISTS dataset_id UUID REFERENCES public.neon_eeg_datasets(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS actual_class INTEGER;

CREATE TABLE IF NOT EXISTS public.neon_training_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    dataset_id UUID NOT NULL REFERENCES public.neon_eeg_datasets(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'completed', 'failed', 'cancelled')),
    model_type TEXT NOT NULL DEFAULT 'lstm',
    classification_mode TEXT NOT NULL DEFAULT 'binary' CHECK (classification_mode IN ('binary', 'multiclass')),
    epochs INTEGER NOT NULL CHECK (epochs > 0 AND epochs <= 500),
    batch_size INTEGER NOT NULL CHECK (batch_size > 0 AND batch_size <= 1024),
    progress DOUBLE PRECISION NOT NULL DEFAULT 0.0 CHECK (progress >= 0.0 AND progress <= 100.0),
    logs JSONB NOT NULL DEFAULT '[]'::jsonb,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_neon_ml_models_dataset_id ON public.neon_ml_models(dataset_id);
CREATE INDEX IF NOT EXISTS idx_neon_predictions_model_id ON public.neon_predictions(model_id);
CREATE INDEX IF NOT EXISTS idx_neon_training_jobs_user_id ON public.neon_training_jobs(user_id);
