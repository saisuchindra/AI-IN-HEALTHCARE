-- 003_neon_postgres_schema.sql
-- Lakebase Postgres schema for Neon (standalone Postgres without Supabase auth/storage schemas)

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE IF NOT EXISTS public.neon_eeg_datasets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    dataset_name TEXT NOT NULL CHECK (char_length(dataset_name) > 0 AND char_length(dataset_name) <= 255),
    storage_path TEXT NOT NULL,
    file_size BIGINT NOT NULL CHECK (file_size > 0),
    file_format TEXT NOT NULL CHECK (file_format IN ('csv', 'edf')),
    total_samples INTEGER CHECK (total_samples IS NULL OR total_samples >= 0),
    feature_count INTEGER CHECK (feature_count IS NULL OR feature_count >= 0),
    class_distribution JSONB,
    validation_status TEXT NOT NULL DEFAULT 'pending' CHECK (validation_status IN ('pending', 'valid', 'invalid')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.neon_ml_models (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    model_type TEXT NOT NULL DEFAULT 'lstm',
    classification_mode TEXT NOT NULL DEFAULT 'binary' CHECK (classification_mode IN ('binary', 'multiclass')),
    evaluation_metrics JSONB,
    is_active BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.neon_predictions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    model_id UUID REFERENCES public.neon_ml_models(id) ON DELETE CASCADE,
    prediction_type TEXT NOT NULL DEFAULT 'classification',
    predicted_class INTEGER NOT NULL,
    confidence DOUBLE PRECISION NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    probabilities JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_neon_datasets_user_id ON public.neon_eeg_datasets(user_id);
CREATE INDEX IF NOT EXISTS idx_neon_models_user_id ON public.neon_ml_models(user_id);
CREATE INDEX IF NOT EXISTS idx_neon_predictions_user_id ON public.neon_predictions(user_id);
