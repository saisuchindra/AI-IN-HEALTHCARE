"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, ArrowRight, Database, Sparkles } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import type {
  DatasetRecord,
  DatasetSample,
  ModelArtifactsResponse,
  ModelRecord,
  PredictionHistoryRecord,
  TrainingJobRecord,
} from "@/lib/types";
import { formatDateTime, formatPercent } from "@/lib/utils";
import { InsightCards, type Insight } from "@/components/ui/insight-cards";
import {
  MotionSurface,
  PageTransition,
  SkeletonChart,
  SkeletonKpiRow,
} from "@/components/ui/motion";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  EmptyState,
} from "@/components/ui/primitives";

export default function DashboardOverviewPage() {
  const { user, loading: authLoading } = useAuth();
  const [datasets, setDatasets] = useState<DatasetRecord[]>([]);
  const [models, setModels] = useState<ModelRecord[]>([]);
  const [predictions, setPredictions] = useState<PredictionHistoryRecord[]>([]);
  const [jobs, setJobs] = useState<TrainingJobRecord[]>([]);
  const [sampleWaveform, setSampleWaveform] = useState<DatasetSample | null>(null);
  const [artifacts, setArtifacts] = useState<ModelArtifactsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (authLoading || !user) return;
    let active = true;
    setLoading(true);
    setError(null);

    Promise.all([
      api.listDatasets(),
      api.listModels(),
      api.getPredictionHistory(),
      api.listTrainingJobs(),
    ])
      .then(async ([dsList, mdlList, predList, jobList]) => {
        if (!active) return;
        setDatasets(dsList);
        setModels(mdlList);
        setPredictions(predList);
        setJobs(jobList);

        if (dsList.length > 0) {
          try {
            const samplesResp = await api.getDatasetSamples(dsList[0].id, {
              offset: 0,
              limit: 1,
            });
            if (active && samplesResp.samples.length > 0) {
              setSampleWaveform(samplesResp.samples[0]);
            }
          } catch {
            // Optional preview
          }
        }

        const activeModel = mdlList.find((m) => m.is_active) || mdlList[0];
        if (activeModel) {
          try {
            const art = await api.getModelArtifacts(activeModel.id);
            if (active) setArtifacts(art);
          } catch {
            // Optional preview
          }
        }
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load dashboard data.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [authLoading, user]);

  const activeModel = models.find((m) => m.is_active) || models[0] || null;
  const metrics = activeModel?.evaluation_metrics || null;
  const totalSamples = datasets.reduce((acc, d) => acc + (d.total_samples || 0), 0);

  const insights: Insight[] = [
    {
      id: "samples",
      label: "EEG Samples",
      value: totalSamples.toLocaleString(),
      spark: [40, 55, 65, 70, 85, 100],
      note: `${datasets[0]?.feature_count || 178} features/window`,
    },
    {
      id: "datasets",
      label: "Datasets",
      value: String(datasets.length),
      spark: [30, 50, 70, 100],
      note: datasets[0]?.validation_status === "valid" ? "Validated in Neon" : "Pending",
    },
    {
      id: "models",
      label: "Active Models",
      value: String(models.filter((m) => m.is_active).length),
      spark: [40, 60, 80, 100],
      note: activeModel ? `LSTM v${activeModel.model_version}` : "None trained",
    },
    {
      id: "predictions",
      label: "Predictions",
      value: String(predictions.length),
      spark: [20, 45, 60, 75, 90, 100],
      note: "Persisted in Neon",
    },
    {
      id: "accuracy",
      label: "Test Accuracy",
      value: metrics ? formatPercent(metrics.accuracy) : "—",
      spark: [70, 80, 88, 92, 95, 97],
      note: "Held-out evaluation",
    },
    {
      id: "recall",
      label: "Seizure Recall",
      value: metrics ? formatPercent(metrics.recall) : "—",
      spark: [65, 75, 82, 87, 90, 91],
      note: "Class 1 sensitivity",
    },
  ];

  const waveformData =
    sampleWaveform?.signal.map((val, idx) => ({ step: idx + 1, amplitude: val })) || [];

  const perfBarData = metrics
    ? [
        { metric: "Accuracy", value: Number((metrics.accuracy * 100).toFixed(2)) },
        { metric: "Precision", value: Number((metrics.precision * 100).toFixed(2)) },
        { metric: "Recall", value: Number((metrics.recall * 100).toFixed(2)) },
        { metric: "F1 Score", value: Number((metrics.f1_score * 100).toFixed(2)) },
        ...(metrics.roc_auc !== null
          ? [{ metric: "ROC-AUC", value: Number((metrics.roc_auc * 100).toFixed(2)) }]
          : []),
      ]
    : [];

  const classDistData = datasets[0]?.class_distribution
    ? Object.entries(datasets[0].class_distribution).map(([cls, count]) => ({
        label: `Class ${cls}`,
        count,
        isSeizure: cls === "1",
      }))
    : [];

  const historyCurveData =
    artifacts?.training_history?.loss?.map((loss, i) => ({
      epoch: i + 1,
      trainLoss: Number(loss.toFixed(4)),
      valLoss: Number((artifacts.training_history.val_loss?.[i] ?? 0).toFixed(4)),
    })) || [];

  const predDistCounts = predictions.reduce(
    (acc, p) => {
      if (p.predicted_class === 1) acc.seizure += 1;
      else acc.nonSeizure += 1;
      return acc;
    },
    { seizure: 0, nonSeizure: 0 },
  );

  return (
    <PageTransition>
      {/* Clinical Header Summary */}
      <div className="flex flex-col justify-between gap-4 rounded-xl border border-slate-200/90 bg-white p-5 shadow-[0_1px_2px_rgba(15,23,42,0.03)] sm:flex-row sm:items-center">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base font-semibold tracking-tight text-slate-900">
              EEG Seizure Classification Telemetry
            </h2>
            {activeModel && (
              <Badge variant="info">
                Active: {activeModel.model_name} v{activeModel.model_version}
              </Badge>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Real-time metrics, 178-step EEG waveforms, and classification logs from FastAPI &amp; Neon PostgreSQL.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          <Link href="/eeg-analysis">
            <Button size="sm" variant="outline">
              <Activity className="size-3.5 text-teal-600" /> Analyze EEG
            </Button>
          </Link>
          <Link href="/predictions">
            <Button size="sm" variant="secondary">
              <Sparkles className="size-3.5" /> Run Classification
            </Button>
          </Link>
        </div>
      </div>

      {error && <AlertBanner variant="danger" title="Backend Connection Issue" message={error} />}

      {/* KPI Row */}
      {loading ? <SkeletonKpiRow /> : <InsightCards insights={insights} variant="Grid" />}

      {/* Primary Charts Grid */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        {/* Real EEG Waveform */}
        <MotionSurface delay={0.05}>
          <Card>
            <CardHeader className="flex flex-row items-center justify-between gap-2">
              <div>
                <CardTitle>EEG Signal Trace (178 Time Steps)</CardTitle>
                <CardDescription>
                  {sampleWaveform
                    ? `Sample ${sampleWaveform.sample_id} · Label ${sampleWaveform.label} (${sampleWaveform.is_seizure ? "Seizure-related" : "Non-seizure"})`
                    : "Real EEG trace from registered Neon dataset"}
                </CardDescription>
              </div>
              <Link
                href="/eeg-analysis"
                className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:text-teal-800"
              >
                Open Lab <ArrowRight className="size-3" />
              </Link>
            </CardHeader>
            <CardContent>
              {loading ? (
                <SkeletonChart height="h-60" />
              ) : waveformData.length > 0 ? (
                <div className="h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={waveformData}>
                      <defs>
                        <linearGradient id="eegFill" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#0284c7" stopOpacity={0.2} />
                          <stop offset="95%" stopColor="#0284c7" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                      <XAxis dataKey="step" tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                      <YAxis tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                      <ReferenceLine y={0} stroke="#cbd5e1" strokeDasharray="2 2" />
                      <Tooltip
                        contentStyle={{
                          borderRadius: 8,
                          border: "1px solid #e2e8f0",
                          fontSize: 12,
                        }}
                      />
                      <Area
                        type="monotone"
                        dataKey="amplitude"
                        stroke="#0284c7"
                        strokeWidth={1.75}
                        fill="url(#eegFill)"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  icon={<Activity className="size-5" />}
                  title="No EEG sample available"
                  description="Register or upload a dataset to visualize real 178-point EEG waveforms."
                />
              )}
            </CardContent>
          </Card>
        </MotionSurface>

        {/* Model Evaluation Metrics */}
        <MotionSurface delay={0.1}>
          <Card>
            <CardHeader className="flex flex-row items-center justify-between gap-2">
              <div>
                <CardTitle>Held-Out Test Evaluation</CardTitle>
                <CardDescription>
                  {activeModel
                    ? `${activeModel.model_name} v${activeModel.model_version} · ${activeModel.classification_mode} mode`
                    : "Test-set classification metrics"}
                </CardDescription>
              </div>
              <Link
                href="/performance"
                className="inline-flex items-center gap-1 text-xs font-medium text-teal-700 hover:text-teal-800"
              >
                Full Report <ArrowRight className="size-3" />
              </Link>
            </CardHeader>
            <CardContent>
              {loading ? (
                <SkeletonChart height="h-60" />
              ) : perfBarData.length > 0 ? (
                <div className="h-60 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={perfBarData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                      <XAxis dataKey="metric" tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                      <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                      <Tooltip
                        formatter={(v) => `${v}%`}
                        contentStyle={{
                          borderRadius: 8,
                          border: "1px solid #e2e8f0",
                          fontSize: 12,
                        }}
                      />
                      <Bar dataKey="value" fill="#0d9488" radius={[6, 6, 0, 0]} maxBarSize={44} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  icon={<Sparkles className="size-5" />}
                  title="No trained model yet"
                  description="Train an LSTM model to view accuracy, precision, recall, F1, and ROC-AUC."
                />
              )}
            </CardContent>
          </Card>
        </MotionSurface>

        {/* Dataset Class Distribution */}
        <MotionSurface delay={0.12}>
          <Card>
            <CardHeader>
              <CardTitle>Dataset Class Distribution</CardTitle>
              <CardDescription>
                {datasets[0]
                  ? `${datasets[0].dataset_name} (${datasets[0].total_samples?.toLocaleString()} samples)`
                  : "Original 5-class distribution"}
              </CardDescription>
            </CardHeader>
            <CardContent>
              {loading ? (
                <SkeletonChart height="h-56" />
              ) : classDistData.length > 0 ? (
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={classDistData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                      <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                      <YAxis tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                      <Tooltip
                        contentStyle={{
                          borderRadius: 8,
                          border: "1px solid #e2e8f0",
                          fontSize: 12,
                        }}
                      />
                      <Bar dataKey="count" radius={[6, 6, 0, 0]} maxBarSize={44}>
                        {classDistData.map((entry, idx) => (
                          <Cell
                            key={idx}
                            fill={entry.isSeizure ? "#e11d48" : "#334155"}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  icon={<Database className="size-5" />}
                  title="No dataset registered"
                  description="Upload an EEG CSV dataset to view class balance."
                />
              )}
            </CardContent>
          </Card>
        </MotionSurface>

        {/* Training Loss Curve */}
        <MotionSurface delay={0.15}>
          <Card>
            <CardHeader>
              <CardTitle>LSTM Training &amp; Validation Loss</CardTitle>
              <CardDescription>
                Epoch-by-epoch convergence from saved training history
              </CardDescription>
            </CardHeader>
            <CardContent>
              {loading ? (
                <SkeletonChart height="h-56" />
              ) : historyCurveData.length > 0 ? (
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={historyCurveData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                      <XAxis dataKey="epoch" tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                      <YAxis tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                      <Tooltip
                        contentStyle={{
                          borderRadius: 8,
                          border: "1px solid #e2e8f0",
                          fontSize: 12,
                        }}
                      />
                      <Line
                        type="monotone"
                        dataKey="trainLoss"
                        name="Train Loss"
                        stroke="#0284c7"
                        strokeWidth={2}
                        dot={false}
                      />
                      <Line
                        type="monotone"
                        dataKey="valLoss"
                        name="Val Loss"
                        stroke="#0d9488"
                        strokeWidth={2}
                        dot={false}
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  icon={<Activity className="size-5" />}
                  title="No training history available"
                  description="Training curves appear once a model finishes training."
                />
              )}
            </CardContent>
          </Card>
        </MotionSurface>
      </div>

      {/* Recent Activity & System Snapshot */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Recent Prediction Activity</CardTitle>
              <CardDescription>Latest classifications persisted in Neon PostgreSQL</CardDescription>
            </div>
            <Link
              href="/history"
              className="text-xs font-medium text-teal-700 hover:text-teal-800"
            >
              View all ({predictions.length})
            </Link>
          </CardHeader>
          <CardContent className="p-0">
            {predictions.length > 0 ? (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-100 bg-slate-50/80 text-[11px] uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-2.5">Prediction ID</th>
                      <th className="px-4 py-2.5">Predicted Class</th>
                      <th className="px-4 py-2.5">Actual</th>
                      <th className="px-4 py-2.5">Confidence</th>
                      <th className="px-4 py-2.5">Timestamp</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {predictions.slice(0, 6).map((p) => (
                      <tr key={p.id} className="transition-colors hover:bg-slate-50/80">
                        <td className="px-4 py-2.5 font-mono text-[11px] text-slate-600">
                          {p.id.slice(0, 8)}…
                        </td>
                        <td className="px-4 py-2.5">
                          <Badge variant={p.predicted_class === 1 ? "danger" : "success"}>
                            {p.predicted_class === 1 ? "Seizure-related (1)" : "Non-seizure (0)"}
                          </Badge>
                        </td>
                        <td className="px-4 py-2.5 font-mono text-slate-600">
                          {p.actual_class !== null && p.actual_class !== undefined
                            ? p.actual_class
                            : "—"}
                        </td>
                        <td className="px-4 py-2.5 font-mono font-medium text-slate-900">
                          {formatPercent(p.confidence)}
                        </td>
                        <td className="px-4 py-2.5 text-slate-500">
                          {formatDateTime(p.created_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="p-5">
                <EmptyState
                  icon={<Sparkles className="size-5" />}
                  title="No predictions yet"
                  description="Run an EEG classification on the Prediction Analysis page."
                />
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Pipeline Snapshot</CardTitle>
            <CardDescription>Live Neon &amp; model summary</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2.5">
              <span className="text-slate-600">Seizure-related predictions</span>
              <Badge variant="danger">{predDistCounts.seizure}</Badge>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2.5">
              <span className="text-slate-600">Non-seizure predictions</span>
              <Badge variant="success">{predDistCounts.nonSeizure}</Badge>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2.5">
              <span className="text-slate-600">Active model version</span>
              <span className="font-mono font-semibold text-slate-900">
                {activeModel ? `v${activeModel.model_version}` : "—"}
              </span>
            </div>
            <div className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2.5">
              <span className="text-slate-600">Training jobs logged</span>
              <span className="font-mono font-semibold text-slate-900">{jobs.length}</span>
            </div>
          </CardContent>
        </Card>
      </div>
    </PageTransition>
  );
}
