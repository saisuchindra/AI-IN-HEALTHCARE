export interface AuthUser {
  id: string;
  email: string;
  role: "user" | "admin";
}

export interface HealthResponse {
  success: boolean;
  status: string;
  service: string;
  version: string;
  supabase_configured: boolean;
  neon_postgres: {
    configured: boolean;
    connected: boolean;
    database?: string | null;
    branch?: string | null;
  };
  timestamp: string;
}

export interface DatasetRecord {
  id: string;
  user_id: string;
  dataset_name: string;
  storage_path?: string;
  file_size: number;
  file_format: string;
  total_samples: number | null;
  feature_count: number | null;
  class_distribution: Record<string, number> | null;
  validation_status: "pending" | "valid" | "invalid";
  validation_summary: Record<string, unknown> | null;
  created_at: string;
}

export interface DatasetSample {
  row_index: number;
  sample_id: string;
  label: number;
  is_seizure: boolean;
  signal: number[];
}

export interface DatasetSamplesResponse {
  dataset_id: string;
  dataset_name: string;
  total_matching: number;
  feature_count: number;
  samples: DatasetSample[];
}

export interface PreprocessingResponse {
  success: boolean;
  dataset_id: string;
  classification_mode: string;
  num_classes: number;
  feature_count: number;
  train_samples: number;
  val_samples: number;
  test_samples: number;
  split_strategy: string;
  leakage_warning: string | null;
  class_distribution_train: Record<string, number>;
  class_distribution_val: Record<string, number>;
  class_distribution_test: Record<string, number>;
}

export interface TrainingJobRecord {
  id: string;
  user_id: string;
  dataset_id: string;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  model_type: string;
  classification_mode: string;
  epochs: number;
  batch_size: number;
  progress: number;
  logs: string[];
  started_at: string | null;
  completed_at: string | null;
  error_message: string | null;
  created_at: string;
}

export interface EvaluationMetrics {
  accuracy: number;
  precision: number;
  recall: number;
  f1_score: number;
  roc_auc: number | null;
  confusion_matrix: number[][];
  final_training_loss: number | null;
  final_validation_loss: number | null;
  best_validation_loss: number | null;
  test_set_samples: number;
  test_set_composition: Record<string, number>;
  class_imbalance_ratio: number;
  generated_plots: string[];
  reliability_note: string;
  split_strategy?: string;
  leakage_warning?: string;
  training_duration_seconds?: number;
}

export interface ModelRecord {
  id: string;
  user_id: string;
  dataset_id?: string | null;
  training_job_id?: string | null;
  model_name: string;
  model_version: string;
  storage_path?: string;
  model_type: string;
  classification_mode: "binary" | "multiclass";
  evaluation_metrics: EvaluationMetrics | null;
  model_architecture?: Record<string, unknown> | null;
  training_samples?: number | null;
  validation_samples?: number | null;
  test_samples?: number | null;
  is_active: boolean;
  created_at: string;
}

export interface ModelMetricsResponse {
  model_id: string;
  model_name: string;
  model_version: string;
  classification_mode: string;
  evaluation_metrics: EvaluationMetrics;
  clinical_disclaimer: string;
}

export interface ModelArtifactsResponse {
  model_id: string;
  model_version: string;
  training_history: {
    loss?: number[];
    val_loss?: number[];
    accuracy?: number[];
    val_accuracy?: number[];
  };
  model_config: Record<string, unknown>;
}

export interface PredictionResponse {
  success: boolean;
  prediction_id: string | null;
  prediction: string;
  class_label: number;
  probability: number;
  probabilities: Record<string, number>;
  model_id: string;
  model_version: string;
  classification_mode: string;
  prediction_type: string;
  disclaimer: string;
}

export interface BatchPredictionResponse {
  success: boolean;
  total_samples: number;
  model_id: string;
  model_version: string;
  classification_mode: string;
  prediction_type: string;
  predictions: Array<{
    row_index: number;
    prediction: string;
    class_label: number;
    probability: number;
    probabilities: Record<string, number>;
  }>;
  disclaimer: string;
}

export interface PredictionHistoryRecord {
  id: string;
  user_id: string;
  dataset_id?: string | null;
  model_id: string;
  prediction_type: string;
  predicted_class: number;
  actual_class?: number | null;
  confidence: number;
  probabilities: Record<string, number>;
  created_at: string;
}

export interface AdminDashboardResponse {
  success: boolean;
  database?: HealthResponse["neon_postgres"];
  summary: {
    total_datasets: number;
    total_training_jobs: number;
    running_training_jobs: number;
    failed_training_jobs: number;
    total_models: number;
    total_predictions: number;
  };
}
