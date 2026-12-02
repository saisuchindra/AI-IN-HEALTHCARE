"use client";

import { useEffect, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3 } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import type {
  ModelArtifactsResponse,
  ModelMetricsResponse,
  ModelRecord,
} from "@/lib/types";
import { formatDateTime, formatPercent } from "@/lib/utils";
import { PageTransition, SkeletonChart, SkeletonKpiRow } from "@/components/ui/motion";
import {
  AlertBanner,
  Badge,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
} from "@/components/ui/primitives";

export default function ModelPerformancePage() {
  const { user, loading: authLoading } = useAuth();
  const [models, setModels] = useState<ModelRecord[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [metricsResp, setMetricsResp] = useState<ModelMetricsResponse | null>(null);
  const [artifacts, setArtifacts] = useState<ModelArtifactsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (authLoading || !user) return;
    api
      .listModels()
      .then((list) => {
        setModels(list);
        const active = list.find((m) => m.is_active) || list[0];
        if (active) setSelectedId(active.id);
        else setLoading(false);
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : "Failed to load models.");
        setLoading(false);
      });
  }, [authLoading, user]);

  useEffect(() => {
    if (!selectedId) return;
    setLoading(true);
    setError(null);
    Promise.all([api.getModelMetrics(selectedId), api.getModelArtifacts(selectedId)])
      .then(([m, a]) => {
        setMetricsResp(m);
        setArtifacts(a);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load model metrics."))
      .finally(() => setLoading(false));
  }, [selectedId]);

  const m = metricsResp?.evaluation_metrics;
  const cm = m?.confusion_matrix || [];
  const lossCurve =
    artifacts?.training_history?.loss?.map((l, i) => ({
      epoch: i + 1,
      trainLoss: Number(l.toFixed(4)),
      valLoss: Number((artifacts.training_history.val_loss?.[i] ?? 0).toFixed(4)),
      trainAcc: Number(((artifacts.training_history.accuracy?.[i] ?? 0) * 100).toFixed(2)),
      valAcc: Number(((artifacts.training_history.val_accuracy?.[i] ?? 0) * 100).toFixed(2)),
    })) || [];

  const selectedModel = models.find((x) => x.id === selectedId);

  return (
    <PageTransition>
      {error && <AlertBanner variant="danger" message={error} />}

      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle>Trained LSTM Model Evaluation</CardTitle>
            <CardDescription>
              Real held-out test set metrics retrieved from Neon PostgreSQL &amp; saved artifacts
            </CardDescription>
          </div>
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs focus:border-teal-500 focus:outline-none"
          >
            {models.map((mdl) => (
              <option key={mdl.id} value={mdl.id}>
                {mdl.model_name} v{mdl.model_version} ({mdl.classification_mode})
              </option>
            ))}
          </select>
        </CardHeader>
      </Card>

      {loading ? (
        <>
          <SkeletonKpiRow count={6} />
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <SkeletonChart />
            <SkeletonChart />
          </div>
        </>
      ) : m ? (
        <>
          <div className="grid grid-cols-2 gap-3.5 sm:grid-cols-3 lg:grid-cols-6">
            {[
              { label: "Accuracy", value: formatPercent(m.accuracy) },
              { label: "Precision", value: formatPercent(m.precision) },
              { label: "Recall", value: formatPercent(m.recall) },
              { label: "F1-Score", value: formatPercent(m.f1_score) },
              { label: "ROC-AUC", value: m.roc_auc !== null ? formatPercent(m.roc_auc) : "—" },
              { label: "Test Samples", value: m.test_set_samples.toLocaleString() },
            ].map((item) => (
              <Card key={item.label} className="transition-colors hover:border-teal-500/40">
                <CardContent className="p-4">
                  <p className="text-[11px] font-medium uppercase tracking-wider text-slate-500">
                    {item.label}
                  </p>
                  <p className="mt-1.5 font-mono text-2xl font-semibold text-slate-900">
                    {item.value}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Confusion Matrix */}
            <Card>
              <CardHeader>
                <CardTitle>Test-Set Confusion Matrix</CardTitle>
                <CardDescription>
                  Class imbalance ratio {m.class_imbalance_ratio}:1 · Best val loss{" "}
                  {m.best_validation_loss?.toFixed(4) ?? "—"}
                </CardDescription>
              </CardHeader>
              <CardContent>
                {cm.length === 2 ? (
                  <div className="grid grid-cols-3 gap-2.5 text-center text-xs">
                    <div />
                    <div className="font-semibold text-slate-500">Pred Non-seizure</div>
                    <div className="font-semibold text-slate-500">Pred Seizure</div>

                    <div className="flex items-center justify-end pr-2 font-semibold text-slate-500">
                      True Non-seizure
                    </div>
                    <div className="rounded-xl border border-emerald-200 bg-emerald-50/80 p-4 font-mono text-xl font-bold text-emerald-800">
                      {cm[0][0]}
                      <div className="mt-0.5 text-[10px] font-medium uppercase tracking-wider text-emerald-700">
                        True Negative
                      </div>
                    </div>
                    <div className="rounded-xl border border-amber-200 bg-amber-50/80 p-4 font-mono text-xl font-bold text-amber-800">
                      {cm[0][1]}
                      <div className="mt-0.5 text-[10px] font-medium uppercase tracking-wider text-amber-700">
                        False Positive
                      </div>
                    </div>

                    <div className="flex items-center justify-end pr-2 font-semibold text-slate-500">
                      True Seizure
                    </div>
                    <div className="rounded-xl border border-rose-200 bg-rose-50/80 p-4 font-mono text-xl font-bold text-rose-800">
                      {cm[1][0]}
                      <div className="mt-0.5 text-[10px] font-medium uppercase tracking-wider text-rose-700">
                        False Negative
                      </div>
                    </div>
                    <div className="rounded-xl border border-sky-200 bg-sky-50/80 p-4 font-mono text-xl font-bold text-sky-900">
                      {cm[1][1]}
                      <div className="mt-0.5 text-[10px] font-medium uppercase tracking-wider text-sky-700">
                        True Positive
                      </div>
                    </div>
                  </div>
                ) : (
                  <pre className="rounded-lg bg-slate-50 p-3 font-mono text-xs">
                    {JSON.stringify(cm, null, 2)}
                  </pre>
                )}
              </CardContent>
            </Card>

            {/* Metadata & Reliability */}
            <Card>
              <CardHeader>
                <CardTitle>Model Metadata &amp; Reliability Context</CardTitle>
                <CardDescription>Saved artifact and split details</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="flex justify-between">
                  <span className="text-slate-500">Model ID</span>
                  <span className="font-mono">{selectedModel?.id}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Version / Status</span>
                  <Badge variant={selectedModel?.is_active ? "success" : "neutral"}>
                    v{selectedModel?.model_version} ·{" "}
                    {selectedModel?.is_active ? "Active" : "Archived"}
                  </Badge>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Train / Val / Test</span>
                  <span className="font-mono">
                    {selectedModel?.training_samples ?? "—"} /{" "}
                    {selectedModel?.validation_samples ?? "—"} / {m.test_set_samples}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Trained At</span>
                  <span>{formatDateTime(selectedModel?.created_at)}</span>
                </div>
                <AlertBanner variant="warning" message={m.reliability_note} />
                {m.leakage_warning && (
                  <AlertBanner variant="info" message={m.leakage_warning} />
                )}
              </CardContent>
            </Card>

            {/* Loss Curve */}
            <Card>
              <CardHeader>
                <CardTitle>Training vs Validation Loss</CardTitle>
              </CardHeader>
              <CardContent className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={lossCurve}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                    <XAxis dataKey="epoch" tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                    <YAxis tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                    <Tooltip
                      contentStyle={{ borderRadius: 8, border: "1px solid #e2e8f0", fontSize: 12 }}
                    />
                    <Line type="monotone" dataKey="trainLoss" name="Train Loss" stroke="#0284c7" strokeWidth={2} />
                    <Line type="monotone" dataKey="valLoss" name="Val Loss" stroke="#0d9488" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>

            {/* Accuracy Curve */}
            <Card>
              <CardHeader>
                <CardTitle>Training vs Validation Accuracy (%)</CardTitle>
              </CardHeader>
              <CardContent className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={lossCurve}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                    <XAxis dataKey="epoch" tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                    <YAxis domain={[50, 100]} tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                    <Tooltip
                      contentStyle={{ borderRadius: 8, border: "1px solid #e2e8f0", fontSize: 12 }}
                    />
                    <Line type="monotone" dataKey="trainAcc" name="Train Acc %" stroke="#0f172a" strokeWidth={2} />
                    <Line type="monotone" dataKey="valAcc" name="Val Acc %" stroke="#0284c7" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </CardContent>
            </Card>
          </div>
        </>
      ) : (
        <EmptyState
          icon={<BarChart3 className="size-5" />}
          title="No evaluation metrics loaded"
          description="Select a trained LSTM model to inspect its test-set evaluation."
        />
      )}
    </PageTransition>
  );
}
