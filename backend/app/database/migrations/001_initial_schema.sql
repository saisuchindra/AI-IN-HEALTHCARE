-- 001_initial_schema.sql
-- Supabase PostgreSQL schema for AI-Based Seizure Classification Using EEG Signals and LSTM Networks

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. User Profiles
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    full_name TEXT,
    role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'admin')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Automatically create a profile row when a new auth user signs up
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    INSERT INTO public.profiles (id, full_name, role)
    VALUES (
        NEW.id,
        COALESCE(NEW.raw_user_meta_data->>'full_name', ''),
        'user'
    )
    ON CONFLICT (id) DO NOTHING;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

-- 2. EEG Datasets metadata (raw arrays are stored in Supabase Storage, never in PostgreSQL)
CREATE TABLE IF NOT EXISTS public.eeg_datasets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    dataset_name TEXT NOT NULL CHECK (char_length(dataset_name) > 0 AND char_length(dataset_name) <= 255),
    storage_path TEXT NOT NULL,
    file_size BIGINT NOT NULL CHECK (file_size > 0),
    file_format TEXT NOT NULL CHECK (file_format IN ('csv', 'edf')),
    total_samples INTEGER CHECK (total_samples IS NULL OR total_samples >= 0),
    feature_count INTEGER CHECK (feature_count IS NULL OR feature_count >= 0),
    class_distribution JSONB,
    validation_status TEXT NOT NULL DEFAULT 'pending' CHECK (validation_status IN ('pending', 'valid', 'invalid')),
    validation_summary JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 3. Training Jobs
CREATE TABLE IF NOT EXISTS public.training_jobs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    dataset_id UUID NOT NULL REFERENCES public.eeg_datasets(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'completed', 'failed', 'cancelled')),
    model_type TEXT NOT NULL DEFAULT 'lstm',
    classification_mode TEXT NOT NULL DEFAULT 'binary' CHECK (classification_mode IN ('binary', 'multiclass')),
    epochs INTEGER NOT NULL CHECK (epochs > 0 AND epochs <= 500),
    batch_size INTEGER NOT NULL CHECK (batch_size > 0 AND batch_size <= 1024),
    progress DOUBLE PRECISION NOT NULL DEFAULT 0.0 CHECK (progress >= 0.0 AND progress <= 100.0),
    logs JSONB NOT NULL DEFAULT '[]'::jsonb,
    celery_task_id TEXT,
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 4. ML Models
CREATE TABLE IF NOT EXISTS public.ml_models (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    training_job_id UUID REFERENCES public.training_jobs(id) ON DELETE SET NULL,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    model_type TEXT NOT NULL DEFAULT 'lstm',
    classification_mode TEXT NOT NULL DEFAULT 'binary' CHECK (classification_mode IN ('binary', 'multiclass')),
    evaluation_metrics JSONB,
    is_active BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 5. Predictions History
CREATE TABLE IF NOT EXISTS public.predictions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    model_id UUID NOT NULL REFERENCES public.ml_models(id) ON DELETE CASCADE,
    prediction_type TEXT NOT NULL DEFAULT 'classification',
    predicted_class INTEGER NOT NULL,
    confidence DOUBLE PRECISION NOT NULL CHECK (confidence >= 0.0 AND confidence <= 1.0),
    probabilities JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 6. Audit Logs
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id UUID,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes for query performance
CREATE INDEX IF NOT EXISTS idx_eeg_datasets_user_id ON public.eeg_datasets(user_id);
CREATE INDEX IF NOT EXISTS idx_eeg_datasets_created_at ON public.eeg_datasets(created_at DESC);

CREATE INDEX IF NOT EXISTS idx_training_jobs_user_id ON public.training_jobs(user_id);
CREATE INDEX IF NOT EXISTS idx_training_jobs_dataset_id ON public.training_jobs(dataset_id);
CREATE INDEX IF NOT EXISTS idx_training_jobs_status ON public.training_jobs(status);

CREATE INDEX IF NOT EXISTS idx_ml_models_user_id ON public.ml_models(user_id);
CREATE INDEX IF NOT EXISTS idx_ml_models_is_active ON public.ml_models(user_id, is_active);

CREATE INDEX IF NOT EXISTS idx_predictions_user_id ON public.predictions(user_id);
CREATE INDEX IF NOT EXISTS idx_predictions_model_id ON public.predictions(model_id);
CREATE INDEX IF NOT EXISTS idx_predictions_created_at ON public.predictions(created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_logs_user_id ON public.audit_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at ON public.audit_logs(created_at DESC);
