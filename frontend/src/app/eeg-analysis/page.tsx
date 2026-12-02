"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Brush,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Activity, ChevronLeft, ChevronRight, Play, Sparkles } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import type { DatasetRecord, DatasetSample, PredictionResponse } from "@/lib/types";
import { formatPercent } from "@/lib/utils";
import { PageTransition, SkeletonChart } from "@/components/ui/motion";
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

export default function EegAnalysisPage() {
  const { user, loading: authLoading } = useAuth();
  const { toast } = useToast();
  const [datasets, setDatasets] = useState<DatasetRecord[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>("");
  const [classFilter, setClassFilter] = useState<string>("all");
  const [samples, setSamples] = useState<DatasetSample[]>([]);
  const [selectedSampleIdx, setSelectedSampleIdx] = useState<number>(0);
  const [loadingSamples, setLoadingSamples] = useState(false);
  const [predicting, setPredicting] = useState(false);
  const [prediction, setPrediction] = useState<PredictionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (authLoading || !user) return;
    api
      .listDatasets()
      .then((list) => {
        setDatasets(list);
        if (list.length > 0) setSelectedDatasetId(list[0].id);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load datasets."));
  }, [authLoading, user]);

  useEffect(() => {
    if (!selectedDatasetId) return;
    setLoadingSamples(true);
    setError(null);
    setPrediction(null);
    api
      .getDatasetSamples(selectedDatasetId, {
        offset: 0,
        limit: 20,
        classFilter: classFilter === "all" ? null : Number(classFilter),
      })
      .then((res) => {
        setSamples(res.samples);
        setSelectedSampleIdx(0);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load EEG samples."))
      .finally(() => setLoadingSamples(false));
  }, [selectedDatasetId, classFilter]);

  const currentSample = samples[selectedSampleIdx] || null;

  const chartData = useMemo(
    () =>
      currentSample?.signal.map((v, i) => ({
        timeStep: `t${i + 1}`,
        index: i + 1,
        amplitude: v,
      })) || [],
    [currentSample],
  );

  const signalStats = useMemo(() => {
    if (!currentSample || currentSample.signal.length === 0) return null;
    const arr = currentSample.signal;
    const min = Math.min(...arr);
    const max = Math.max(...arr);
    const mean = arr.reduce((a, b) => a + b, 0) / arr.length;
    const std = Math.sqrt(arr.reduce((a, b) => a + (b - mean) ** 2, 0) / arr.length);
    return { min, max, mean, std };
  }, [currentSample]);

  const handleClassifyWindow = async () => {
    if (!currentSample) return;
    setPredicting(true);
    setError(null);
    try {
      const res = await api.predictSingle(currentSample.signal);
      setPrediction(res);
      toast({
        title: `Classification: ${res.prediction}`,
        description: `Model v${res.model_version} confidence ${formatPercent(res.probability)}.`,
        variant: res.class_label === 1 ? "warning" : "success",
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Classification failed.";
      setError(msg);
      toast({ title: "Classification Failed", description: msg, variant: "error" });
    } finally {
      setPredicting(false);
    }
  };

  return (
    <PageTransition>
      {error && <AlertBanner variant="danger" title="Error" message={error} />}

      {/* Controls Bar */}
      <Card>
        <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle>EEG Recording &amp; Window Selector</CardTitle>
            <CardDescription>
              Inspect real 178-step EEG windows from Neon and run live LSTM classification.
            </CardDescription>
          </div>
          {samples.length > 0 && (
            <div className="flex items-center gap-1.5">
              <Button
                size="sm"
                variant="outline"
                disabled={selectedSampleIdx <= 0}
                onClick={() => {
                  setSelectedSampleIdx((i) => Math.max(0, i - 1));
                  setPrediction(null);
                }}
              >
                <ChevronLeft className="size-3.5" /> Prev
              </Button>
              <span className="px-2 font-mono text-xs text-slate-600">
                {selectedSampleIdx + 1} / {samples.length}
              </span>
              <Button
                size="sm"
                variant="outline"
                disabled={selectedSampleIdx >= samples.length - 1}
                onClick={() => {
                  setSelectedSampleIdx((i) => Math.min(samples.length - 1, i + 1));
                  setPrediction(null);
                }}
              >
                Next <ChevronRight className="size-3.5" />
              </Button>
            </div>
          )}
        </CardHeader>
        <CardContent className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-700">Dataset</label>
            <select
              value={selectedDatasetId}
              onChange={(e) => setSelectedDatasetId(e.target.value)}
              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 focus:border-teal-500 focus:outline-none"
            >
              {datasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.dataset_name} ({d.total_samples?.toLocaleString()} rows)
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-700">Class Filter</label>
            <select
              value={classFilter}
              onChange={(e) => setClassFilter(e.target.value)}
              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 focus:border-teal-500 focus:outline-none"
            >
              <option value="all">All Classes (1–5)</option>
              <option value="1">Class 1 (Seizure Activity)</option>
              <option value="2">Class 2 (Tumor Area)</option>
              <option value="3">Class 3 (Healthy Area)</option>
              <option value="4">Class 4 (Eyes Closed)</option>
              <option value="5">Class 5 (Eyes Open)</option>
            </select>
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-slate-700">EEG Window</label>
            <select
              value={selectedSampleIdx}
              onChange={(e) => {
                setSelectedSampleIdx(Number(e.target.value));
                setPrediction(null);
              }}
              className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 focus:border-teal-500 focus:outline-none"
            >
              {samples.map((s, idx) => (
                <option key={s.row_index} value={idx}>
                  {s.sample_id} · Label {s.label}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-end">
            <Button
              onClick={handleClassifyWindow}
              disabled={!currentSample || predicting}
              variant="secondary"
              className="w-full"
            >
              <Play className="size-3.5" />
              {predicting ? "Classifying..." : "Run LSTM Classification"}
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Main Waveform + Telemetry Split */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between gap-2">
            <div>
              <CardTitle>EEG Signal Waveform Monitor (178 Time Steps)</CardTitle>
              <CardDescription>
                Drag the bottom brush handle to zoom into oscillatory bursts
              </CardDescription>
            </div>
            {currentSample && (
              <Badge variant={currentSample.is_seizure ? "danger" : "success"}>
                Ground Truth: {currentSample.is_seizure ? "Seizure (1)" : `Non-seizure (${currentSample.label})`}
              </Badge>
            )}
          </CardHeader>
          <CardContent>
            {loadingSamples ? (
              <SkeletonChart height="h-80" />
            ) : chartData.length > 0 ? (
              <div className="h-80 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                    <XAxis dataKey="index" tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                    <YAxis tick={{ fontSize: 11, fill: "#64748b" }} stroke="#e2e8f0" />
                    <ReferenceLine y={0} stroke="#cbd5e1" strokeDasharray="3 3" />
                    <Tooltip
                      contentStyle={{
                        borderRadius: 8,
                        border: "1px solid #e2e8f0",
                        fontSize: 12,
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="amplitude"
                      stroke={currentSample?.is_seizure ? "#e11d48" : "#0284c7"}
                      strokeWidth={2}
                      dot={false}
                    />
                    <Brush dataKey="index" height={24} stroke="#0d9488" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState
                icon={<Activity className="size-5" />}
                title="No EEG samples loaded"
                description="Select a valid dataset to inspect its 178-point EEG windows."
              />
            )}
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Signal Telemetry</CardTitle>
              <CardDescription>Amplitude distribution (μV)</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="flex justify-between">
                <span className="text-slate-500">Sample ID</span>
                <span className="font-mono font-medium">{currentSample?.sample_id || "—"}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Window Length</span>
                <span className="font-mono font-medium">178 steps</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Min / Max</span>
                <span className="font-mono font-medium">
                  {signalStats ? `${signalStats.min.toFixed(1)} / ${signalStats.max.toFixed(1)}` : "—"}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Mean ± Std</span>
                <span className="font-mono font-medium">
                  {signalStats ? `${signalStats.mean.toFixed(2)} ± ${signalStats.std.toFixed(2)}` : "—"}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Preprocessing</span>
                <Badge variant="info">StandardScaler (train-fitted)</Badge>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>LSTM Classification Panel</CardTitle>
              <CardDescription>Real inference via trained Keras model</CardDescription>
            </CardHeader>
            <CardContent>
              {prediction ? (
                <div className="space-y-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500">Predicted Class</span>
                    <Badge variant={prediction.class_label === 1 ? "danger" : "success"}>
                      {prediction.prediction}
                    </Badge>
                  </div>
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500">Model Confidence</span>
                    <span className="font-mono text-base font-bold text-slate-900">
                      {formatPercent(prediction.probability)}
                    </span>
                  </div>
                  <div className="space-y-1.5 pt-1">
                    {Object.entries(prediction.probabilities).map(([cls, prob]) => (
                      <div key={cls}>
                        <div className="flex justify-between text-[11px]">
                          <span className="text-slate-600">{cls}</span>
                          <span className="font-mono font-medium">{formatPercent(prob)}</span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                          <div
                            className="h-full bg-teal-600 transition-all"
                            style={{ width: `${Math.round(prob * 100)}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="flex items-center justify-between pt-1">
                    <span className="text-slate-500">Model Version</span>
                    <span className="font-mono">v{prediction.model_version}</span>
                  </div>
                  <AlertBanner
                    variant="warning"
                    message="Model confidence reflects window classification certainty only, not future seizure probability."
                  />
                </div>
              ) : (
                <EmptyState
                  icon={<Sparkles className="size-4" />}
                  title="Ready to classify"
                  description="Click 'Run LSTM Classification' to classify this EEG window."
                />
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </PageTransition>
  );
}
