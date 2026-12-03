import type {
  AdminDashboardResponse,
  AuthUser,
  BatchPredictionResponse,
  DatasetRecord,
  DatasetSamplesResponse,
  HealthResponse,
  ModelArtifactsResponse,
  ModelMetricsResponse,
  ModelRecord,
  PredictionHistoryRecord,
  PredictionResponse,
  PreprocessingResponse,
  TrainingJobRecord,
} from "./types";

function getApiBase(): string {
  if (typeof window === "undefined" && process.env.BACKEND_URL) {
    return new URL("/api", process.env.BACKEND_URL).toString().replace(/\/+$/, "");
  }
  return process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") || "/api";
}

export const TOKEN_STORAGE_KEY = "neuroseize_access_token";

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "API_ERROR") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function request<T>(
  path: string,
  options: RequestInit & { timeoutMs?: number; retries?: number } = {},
): Promise<T> {
  const { timeoutMs = 20000, retries = 0, headers, ...rest } = options;
  const token = getStoredToken();

  const mergedHeaders = new Headers(headers);
  if (token && !mergedHeaders.has("Authorization")) {
    mergedHeaders.set("Authorization", `Bearer ${token}`);
  }
  if (!(rest.body instanceof FormData) && rest.body && !mergedHeaders.has("Content-Type")) {
    mergedHeaders.set("Content-Type", "application/json");
  }

  let attempt = 0;
  while (true) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const res = await fetch(`${getApiBase()}${path}`, {
        ...rest,
        headers: mergedHeaders,
        signal: controller.signal,
      });
      clearTimeout(timer);

      const text = await res.text();
      const data = text ? JSON.parse(text) : null;

      if (!res.ok) {
        const msg =
          data?.error?.message ||
          data?.detail ||
          `Request failed with status ${res.status}`;
        const code = data?.error?.code || "HTTP_ERROR";
        throw new ApiError(msg, res.status, code);
      }
      return data as T;
    } catch (err) {
      clearTimeout(timer);
      if (err instanceof ApiError) {
        throw err;
      }
      if (attempt < retries) {
        attempt += 1;
        await new Promise((r) => setTimeout(r, 400 * attempt));
        continue;
      }
      const message =
        err instanceof Error && err.name === "AbortError"
          ? "Request timed out while contacting the backend."
          : err instanceof Error
            ? err.message
            : "Network error contacting FastAPI backend.";
      throw new ApiError(message, 0, "NETWORK_ERROR");
    }
  }
}

export const api = {
  // Health & Auth
  getHealth: () => request<HealthResponse>("/health", { retries: 1 }),

  issueToken: (payload: {
    email: string;
    role: "user" | "admin";
    user_id?: string;
    admin_secret?: string;
  }) =>
    request<{ success: boolean; access_token: string; user: AuthUser }>("/auth/token", {
      method: "POST",
      body: JSON.stringify(payload),
      timeoutMs: 45000,
      retries: 2,
    }),

  getMe: () => request<AuthUser>("/auth/me"),

  // Datasets
  listDatasets: () => request<DatasetRecord[]>("/datasets", { retries: 1 }),

  getDataset: (datasetId: string) => request<DatasetRecord>(`/datasets/${datasetId}`),

  getDatasetSamples: (
    datasetId: string,
    params: { offset?: number; limit?: number; classFilter?: number | null } = {},
  ) => {
    const qs = new URLSearchParams();
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.classFilter !== null && params.classFilter !== undefined) {
      qs.set("class_filter", String(params.classFilter));
    }
    return request<DatasetSamplesResponse>(
      `/datasets/${datasetId}/samples?${qs.toString()}`,
    );
  },

  uploadDataset: (file: File, datasetName?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (datasetName) form.append("dataset_name", datasetName);
    return request<DatasetRecord>("/datasets/upload", {
      method: "POST",
      body: form,
      timeoutMs: 60000,
    });
  },

  registerDataset: (datasetName: string, filePath: string) =>
    request<DatasetRecord>("/datasets/register", {
      method: "POST",
      body: JSON.stringify({ dataset_name: datasetName, file_path: filePath }),
      timeoutMs: 60000,
    }),

  validateDataset: (datasetId: string) =>
    request<DatasetRecord>(`/datasets/${datasetId}/validate`, { method: "POST" }),

  deleteDataset: (datasetId: string) =>
    request<{ success: boolean; deleted_id: string }>(`/datasets/${datasetId}`, {
      method: "DELETE",
    }),

  // Preprocessing
  preprocessDataset: (
    datasetId: string,
    payload: {
      classification_mode: "binary" | "multiclass";
      test_size?: number;
      val_size?: number;
      random_seed?: number;
      use_group_split?: boolean;
    },
  ) =>
    request<PreprocessingResponse>(`/preprocessing/${datasetId}`, {
      method: "POST",
      body: JSON.stringify(payload),
      timeoutMs: 45000,
    }),

  // Training
  startTraining: (payload: {
    dataset_id: string;
    model_name: string;
    classification_mode: "binary" | "multiclass";
    epochs: number;
    batch_size: number;
    lstm_units_1?: number;
    lstm_units_2?: number;
    dropout_rate?: number;
    dense_units?: number;
    learning_rate?: number;
  }) =>
    request<TrainingJobRecord>("/training/start", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listTrainingJobs: () => request<TrainingJobRecord[]>("/training/jobs"),

  getTrainingJob: (jobId: string) => request<TrainingJobRecord>(`/training/jobs/${jobId}`),

  cancelTrainingJob: (jobId: string) =>
    request<TrainingJobRecord>(`/training/jobs/${jobId}/cancel`, { method: "POST" }),

  // Models
  listModels: () => request<ModelRecord[]>("/models", { retries: 1 }),

  getModel: (modelId: string) => request<ModelRecord>(`/models/${modelId}`),

  getModelMetrics: (modelId: string) =>
    request<ModelMetricsResponse>(`/models/${modelId}/metrics`),

  getModelArtifacts: (modelId: string) =>
    request<ModelArtifactsResponse>(`/models/${modelId}/artifacts`),

  // Predictions
  predictSingle: (signal: number[], modelId?: string) =>
    request<PredictionResponse>("/predictions/single", {
      method: "POST",
      body: JSON.stringify({ signal, model_id: modelId || null }),
      timeoutMs: 30000,
    }),

  predictBatchCsv: (file: File, modelId?: string) => {
    const form = new FormData();
    form.append("file", file);
    if (modelId) form.append("model_id", modelId);
    return request<BatchPredictionResponse>("/predictions/batch", {
      method: "POST",
      body: form,
      timeoutMs: 60000,
    });
  },

  getPredictionHistory: () =>
    request<PredictionHistoryRecord[]>("/predictions/history", { retries: 1 }),

  // Admin
  getAdminDashboard: () => request<AdminDashboardResponse>("/admin/dashboard"),
  getAdminDatasets: () => request<DatasetRecord[]>("/admin/datasets"),
  getAdminTrainingJobs: () => request<TrainingJobRecord[]>("/admin/training-jobs"),
  getAdminModels: () => request<ModelRecord[]>("/admin/models"),
};
