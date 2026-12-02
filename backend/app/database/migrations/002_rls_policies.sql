-- 002_rls_policies.sql
-- Row Level Security (RLS) policies and Supabase Storage bucket configuration

-- Helper function to check admin role safely
CREATE OR REPLACE FUNCTION public.is_admin(uid UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.profiles
        WHERE id = uid AND role = 'admin'
    );
$$;

-- Enable RLS on all tables
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.eeg_datasets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.training_jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ml_models ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.predictions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

-- PROFILES policies
DROP POLICY IF EXISTS "Users can view own profile" ON public.profiles;
CREATE POLICY "Users can view own profile"
    ON public.profiles FOR SELECT
    USING (auth.uid() = id OR public.is_admin(auth.uid()));

DROP POLICY IF EXISTS "Users can update own profile" ON public.profiles;
CREATE POLICY "Users can update own profile"
    ON public.profiles FOR UPDATE
    USING (auth.uid() = id)
    WITH CHECK (auth.uid() = id AND role = (SELECT role FROM public.profiles WHERE id = auth.uid()));

-- EEG_DATASETS policies
DROP POLICY IF EXISTS "Users can view own datasets" ON public.eeg_datasets;
CREATE POLICY "Users can view own datasets"
    ON public.eeg_datasets FOR SELECT
    USING (auth.uid() = user_id OR public.is_admin(auth.uid()));

DROP POLICY IF EXISTS "Users can insert own datasets" ON public.eeg_datasets;
CREATE POLICY "Users can insert own datasets"
    ON public.eeg_datasets FOR INSERT
    WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "Users can update own datasets" ON public.eeg_datasets;
CREATE POLICY "Users can update own datasets"
    ON public.eeg_datasets FOR UPDATE
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "Users can delete own datasets" ON public.eeg_datasets;
CREATE POLICY "Users can delete own datasets"
    ON public.eeg_datasets FOR DELETE
    USING (auth.uid() = user_id);

-- TRAINING_JOBS policies
DROP POLICY IF EXISTS "Users can view own training jobs" ON public.training_jobs;
CREATE POLICY "Users can view own training jobs"
    ON public.training_jobs FOR SELECT
    USING (auth.uid() = user_id OR public.is_admin(auth.uid()));

DROP POLICY IF EXISTS "Users can insert own training jobs" ON public.training_jobs;
CREATE POLICY "Users can insert own training jobs"
    ON public.training_jobs FOR INSERT
    WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "Users can update own training jobs" ON public.training_jobs;
CREATE POLICY "Users can update own training jobs"
    ON public.training_jobs FOR UPDATE
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

-- ML_MODELS policies
DROP POLICY IF EXISTS "Users can view own models" ON public.ml_models;
CREATE POLICY "Users can view own models"
    ON public.ml_models FOR SELECT
    USING (auth.uid() = user_id OR public.is_admin(auth.uid()));

DROP POLICY IF EXISTS "Users can insert own models" ON public.ml_models;
CREATE POLICY "Users can insert own models"
    ON public.ml_models FOR INSERT
    WITH CHECK (auth.uid() = user_id);

DROP POLICY IF EXISTS "Users can update own models" ON public.ml_models;
CREATE POLICY "Users can update own models"
    ON public.ml_models FOR UPDATE
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

-- PREDICTIONS policies
DROP POLICY IF EXISTS "Users can view own predictions" ON public.predictions;
CREATE POLICY "Users can view own predictions"
    ON public.predictions FOR SELECT
    USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "Users can insert own predictions" ON public.predictions;
CREATE POLICY "Users can insert own predictions"
    ON public.predictions FOR INSERT
    WITH CHECK (auth.uid() = user_id);

-- AUDIT_LOGS policies (users view own, admins view all)
DROP POLICY IF EXISTS "Users can view own audit logs" ON public.audit_logs;
CREATE POLICY "Users can view own audit logs"
    ON public.audit_logs FOR SELECT
    USING (auth.uid() = user_id OR public.is_admin(auth.uid()));

DROP POLICY IF EXISTS "Authenticated users can insert own audit logs" ON public.audit_logs;
CREATE POLICY "Authenticated users can insert own audit logs"
    ON public.audit_logs FOR INSERT
    WITH CHECK (auth.uid() = user_id);

-- Storage bucket creation (private bucket)
INSERT INTO storage.buckets (id, name, public)
VALUES ('eeg-datasets', 'eeg-datasets', false)
ON CONFLICT (id) DO NOTHING;

-- Storage RLS: users can only access objects under their own user_id/ prefix
DROP POLICY IF EXISTS "Users can upload own EEG files" ON storage.objects;
CREATE POLICY "Users can upload own EEG files"
    ON storage.objects FOR INSERT
    WITH CHECK (
        bucket_id = 'eeg-datasets'
        AND auth.uid()::text = (storage.foldername(name))[1]
    );

DROP POLICY IF EXISTS "Users can read own EEG files" ON storage.objects;
CREATE POLICY "Users can read own EEG files"
    ON storage.objects FOR SELECT
    USING (
        bucket_id = 'eeg-datasets'
        AND auth.uid()::text = (storage.foldername(name))[1]
    );

DROP POLICY IF EXISTS "Users can delete own EEG files" ON storage.objects;
CREATE POLICY "Users can delete own EEG files"
    ON storage.objects FOR DELETE
    USING (
        bucket_id = 'eeg-datasets'
        AND auth.uid()::text = (storage.foldername(name))[1]
    );
