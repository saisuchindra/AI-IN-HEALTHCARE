"use client";

import { useEffect, useMemo, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Sparkles, UploadCloud } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import type {
  BatchPredictionResponse,
  DatasetRecord,
  ModelRecord,
  PredictionResponse,
} from "@/lib/types";
import { formatPercent } from "@/lib/utils";
import { PageTransition } from "@/components/ui/motion";
import {
  AlertBanner,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/primitives";

export default function PredictionAnalysisPage() {
  const { user, loading: authLoading } = useAuth();
  const { toast } = useToast();
  const [models, setModels] = useState<ModelRecord[]>([]);
  const [datasets, setDatasets] = useState<DatasetRecord[]>([]);
  const [selectedModelId, setSelectedModelId] = useState<string>("");
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>("");
  const [signalText, setSignalText] = useState<string>("");
  const [singleResult, setSingleResult] = useState<PredictionResponse | null>(null);
  const [batchResult, setBatchResult] = useState<BatchPredictionResponse | null>(null);
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (authLoading || !user) return;
    Promise.all([api.listModels(), api.listDatasets()])
      .then(([mdlList, dsList]) => {
        setModels(mdlList);
        setDatasets(dsList);
        const active = mdlList.find((m) => m.is_active) || mdlList[0];
        if (active) setSelectedModelId(active.id);
        if (dsList.length > 0) setSelectedDatasetId(dsList[0].id);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load models."));
  }, [authLoading, user]);

  const parsedSignal = useMemo(() => {
    const vals = signalText
      .split(/[\s,]+/)
      .map((s) => s.trim())
      .filter(Boolean)
      .map(Number);
    return vals.length === 178 && vals.every((n) => Number.isFinite(n)) ? vals : null;
  }, [signalText]);

  const previewData = useMemo(
    () => parsedSignal?.map((v, i) => ({ step: i + 1, amplitude: v })) || [],
    [parsedSignal],
  );

  const handleLoadRealSample = async (seizureClass: number) => {
    if (!selectedDatasetId) return;
    setError(null);
    try {
      const resp = await api.getDatasetSamples(selectedDatasetId, {
        offset: 0,
        limit: 1,
        classFilter: seizureClass,
      });
      if (resp.samples.length > 0) {
        setSignalText(resp.samples[0].signal.join(", "));
        toast({
          title: `Loaded real Class ${seizureClass} EEG window`,
          description: `Sample ${resp.samples[0].sample_id} ready for inference.`,
          variant: "info",
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sample window.");
    }
  };

  const handleRunSingle = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSingleResult(null);
    if (!parsedSignal) {
      setError("Expected exactly 178 finite numeric EEG values.");
      return;
    }

    setRunning(true);
    try {
      const res = await api.predictSingle(parsedSignal, selectedModelId || undefined);
      setSingleResult(res);
      toast({
        title: `Predicted: ${res.prediction}`,
        description: `Saved to Neon (${formatPercent(res.probability)} confidence).`,
        variant: res.class_label === 1 ? "warning" : "success",
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Prediction failed.";
      setError(msg);
      toast({ title: "Prediction Failed", description: msg, variant: "error" });
    } finally {
      setRunning(false);
    }
  };

  const handleRunBatch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!csvFile) return;
    setError(null);
    setBatchResult(null);
    setRunning(true);
    try {
      const res = await api.predictBatchCsv(csvFile, selectedModelId || undefined);
      setBatchResult(res);
      toast({
        title: `Batch Prediction Complete`,
        description: `Classified ${res.total_samples} EEG windows and saved to Neon.`,
        variant: "success",
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Batch prediction failed.";
      setError(msg);
      toast({ title: "Batch Prediction Failed", description: msg, variant: "error" });
    } finally {
      setRunning(false);
    }
  };

  return (
    <PageTransition>
      {error && <AlertBanner variant="danger" message={error} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Single 178-Point EEG Window Classification</CardTitle>
            <CardDescription>
              Load a real sample from your Neon dataset or paste 178 comma-separated EEG values.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleRunSingle} className="space-y-4">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-700">Trained Model</label>
                  <select
                    value={selectedModelId}
                    onChange={(e) => setSelectedModelId(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs focus:border-teal-500 focus:outline-none"
                  >
                    {models.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.model_name} v{m.model_version}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="mb-1.5 block text-xs font-medium text-slate-700">
                    Load Real Sample From
                  </label>
                  <select
                    value={selectedDatasetId}
                    onChange={(e) => setSelectedDatasetId(e.target.value)}
                    className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs focus:border-teal-500 focus:outline-none"
                  >
                    {datasets.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.dataset_name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => void handleLoadRealSample(1)}
                >
                  Load Real Seizure Sample (Class 1)
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => void handleLoadRealSample(2)}
                >
                  Load Real Non-Seizure Sample (Class 2)
                </Button>
              </div>

              {previewData.length > 0 && (
                <div className="rounded-lg border border-slate-100 bg-slate-50/70 p-3">
                  <p className="mb-1 text-[11px] font-medium text-slate-500">
                    Signal Preview (178 points)
                  </p>
                  <div className="h-28 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={previewData}>
                        <XAxis dataKey="step" hide />
                        <YAxis hide />
                        <Tooltip />
                        <Line type="monotone" dataKey="amplitude" stroke="#0284c7" strokeWidth={1.5} dot={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">
                  178 EEG Amplitude Values
                </label>
                <textarea
                  rows={4}
                  value={signalText}
                  onChange={(e) => setSignalText(e.target.value)}
                  placeholder="Paste 178 numeric EEG values separated by commas..."
                  className="w-full rounded-lg border border-slate-200 p-3 font-mono text-xs focus:border-teal-500 focus:outline-none"
                />
              </div>

              <Button type="submit" disabled={running || !signalText.trim()} variant="secondary">
                <Sparkles className="size-3.5" />
                {running ? "Running Inference..." : "Run Real LSTM Prediction"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <div className="space-y-6">
          {singleResult && (
            <Card className="border-teal-200/80">
              <CardHeader>
                <CardTitle>Classification Result (Saved to Neon)</CardTitle>
                <CardDescription>Model v{singleResult.model_version}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Predicted Class</span>
                  <Badge variant={singleResult.class_label === 1 ? "danger" : "success"}>
                    {singleResult.prediction} ({singleResult.class_label})
                  </Badge>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Model Confidence</span>
                  <span className="font-mono text-lg font-bold text-slate-900">
                    {formatPercent(singleResult.probability)}
                  </span>
                </div>
                <div className="space-y-2 pt-1">
                  {Object.entries(singleResult.probabilities).map(([cls, prob]) => (
                    <div key={cls}>
                      <div className="flex justify-between text-[11px]">
                        <span className="text-slate-600">{cls}</span>
                        <span className="font-mono font-medium">{formatPercent(prob)}</span>
                      </div>
                      <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full bg-teal-600 transition-all"
                          style={{ width: `${Math.round(prob * 100)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
                <AlertBanner variant="warning" message={singleResult.disclaimer} />
              </CardContent>
            </Card>
          )}

          <Card>
            <CardHeader>
              <CardTitle>Batch CSV EEG Prediction</CardTitle>
              <CardDescription>
                Upload a CSV containing 178-column EEG windows for batch inference.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleRunBatch} className="space-y-3">
                <input
                  type="file"
                  accept=".csv"
                  onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
                  className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
                />
                <Button type="submit" disabled={!csvFile || running}>
                  <UploadCloud className="size-3.5" />
                  Run Batch CSV Prediction
                </Button>
              </form>

              {batchResult && (
                <div className="mt-4 space-y-2 text-xs">
                  <p className="font-semibold text-slate-900">
                    Processed {batchResult.total_samples} windows (v{batchResult.model_version})
                  </p>
                  <div className="max-h-40 overflow-y-auto rounded-lg border border-slate-100">
                    <table className="w-full text-left text-[11px]">
                      <thead className="bg-slate-50 text-slate-500">
                        <tr>
                          <th className="px-3 py-1.5">Row</th>
                          <th className="px-3 py-1.5">Prediction</th>
                          <th className="px-3 py-1.5">Confidence</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {batchResult.predictions.slice(0, 20).map((item) => (
                          <tr key={item.row_index}>
                            <td className="px-3 py-1.5 font-mono">{item.row_index}</td>
                            <td className="px-3 py-1.5">{item.prediction}</td>
                            <td className="px-3 py-1.5 font-mono">
                              {formatPercent(item.probability)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </PageTransition>
  );
}
