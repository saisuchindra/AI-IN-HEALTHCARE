"use client";

import { useCallback, useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Cpu, Play, RefreshCw, XCircle } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import type { DatasetRecord, TrainingJobRecord } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";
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
  EmptyState,
} from "@/components/ui/primitives";

const trainingSchema = z.object({
  dataset_id: z.string().min(1, "Select a dataset"),
  model_name: z.string().min(2).max(100),
  classification_mode: z.enum(["binary", "multiclass"]),
  epochs: z.number().int().min(1).max(200),
  batch_size: z.number().int().min(4).max(256),
});

type TrainingFormValues = z.infer<typeof trainingSchema>;

export default function TrainingPage() {
  const { user, loading: authLoading } = useAuth();
  const { toast } = useToast();
  const [datasets, setDatasets] = useState<DatasetRecord[]>([]);
  const [jobs, setJobs] = useState<TrainingJobRecord[]>([]);
  const [selectedJob, setSelectedJob] = useState<TrainingJobRecord | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm<TrainingFormValues>({
    resolver: zodResolver(trainingSchema),
    defaultValues: {
      dataset_id: "",
      model_name: "eeg-seizure-lstm",
      classification_mode: "binary",
      epochs: 30,
      batch_size: 32,
    },
  });

  const loadData = useCallback(async () => {
    try {
      const [dsList, jobList] = await Promise.all([
        api.listDatasets(),
        api.listTrainingJobs(),
      ]);
      setDatasets(dsList);
      setJobs(jobList);
      if (dsList.length > 0) setValue("dataset_id", dsList[0].id);
      if (jobList.length > 0) setSelectedJob((prev) => prev || jobList[0]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load training data.");
    }
  }, [setValue]);

  useEffect(() => {
    if (!authLoading && user) void loadData();
  }, [authLoading, user, loadData]);

  const onSubmit = async (values: TrainingFormValues) => {
    setSubmitting(true);
    setError(null);
    try {
      const job = await api.startTraining({
        ...values,
        lstm_units_1: 64,
        lstm_units_2: 32,
        dropout_rate: 0.3,
        dense_units: 32,
        learning_rate: 0.001,
      });
      toast({
        title: "Training Job Queued",
        description: `Job ${job.id.slice(0, 8)}… created in Neon.`,
        variant: "success",
      });
      setSelectedJob(job);
      await loadData();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to start training job.";
      setError(msg);
      toast({ title: "Training Failed", description: msg, variant: "error" });
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancel = async (jobId: string) => {
    try {
      const updated = await api.cancelTrainingJob(jobId);
      setSelectedJob(updated);
      toast({ title: "Job Cancelled", description: `Training job ${jobId.slice(0, 8)}… cancelled.`, variant: "info" });
      await loadData();
    } catch (err) {
      toast({
        title: "Cancel Failed",
        description: err instanceof Error ? err.message : "Failed to cancel job.",
        variant: "error",
      });
    }
  };

  return (
    <PageTransition>
      {error && <AlertBanner variant="danger" message={error} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Configure &amp; Start LSTM Training</CardTitle>
            <CardDescription>
              Architecture: Input(178, 1) → LSTM(64) → Dropout(0.3) → LSTM(32) → Dropout(0.3) → Dense(32, ReLU) → Output
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit(onSubmit)} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label className="mb-1.5 block text-xs font-medium text-slate-700">
                  Training Dataset
                </label>
                <select
                  {...register("dataset_id")}
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs focus:border-teal-500 focus:outline-none"
                >
                  {datasets.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.dataset_name} ({d.total_samples?.toLocaleString()} samples)
                    </option>
                  ))}
                </select>
                {errors.dataset_id && (
                  <p className="mt-1 text-[11px] text-rose-600">{errors.dataset_id.message}</p>
                )}
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Model Name</label>
                <input
                  type="text"
                  {...register("model_name")}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs focus:border-teal-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">
                  Classification Mode
                </label>
                <select
                  {...register("classification_mode")}
                  className="w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs focus:border-teal-500 focus:outline-none"
                >
                  <option value="binary">Mode A: Binary (Class 1 vs 2–5)</option>
                  <option value="multiclass">Mode B: Multiclass (5 Classes)</option>
                </select>
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Epochs</label>
                <input
                  type="number"
                  {...register("epochs", { valueAsNumber: true })}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs focus:border-teal-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="mb-1.5 block text-xs font-medium text-slate-700">Batch Size</label>
                <input
                  type="number"
                  {...register("batch_size", { valueAsNumber: true })}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs focus:border-teal-500 focus:outline-none"
                />
              </div>

              <div className="sm:col-span-2 flex justify-end">
                <Button type="submit" disabled={submitting || datasets.length === 0}>
                  <Play className="size-3.5" />
                  {submitting ? "Queueing Job..." : "Start Training Job"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Selected Job Logs</CardTitle>
              <CardDescription>
                {selectedJob ? `Job ${selectedJob.id.slice(0, 8)}…` : "Select a job below"}
              </CardDescription>
            </div>
            <Button size="sm" variant="outline" onClick={() => void loadData()}>
              <RefreshCw className="size-3" />
            </Button>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {selectedJob ? (
              <>
                <div className="flex items-center justify-between">
                  <span className="text-slate-500">Status</span>
                  <Badge
                    variant={
                      selectedJob.status === "completed"
                        ? "success"
                        : selectedJob.status === "failed"
                          ? "danger"
                          : "info"
                    }
                  >
                    {selectedJob.status}
                  </Badge>
                </div>
                <div>
                  <div className="mb-1 flex justify-between text-[11px] text-slate-500">
                    <span>Progress</span>
                    <span className="font-mono">{selectedJob.progress}%</span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                    <div
                      className="h-full bg-teal-600 transition-all"
                      style={{ width: `${selectedJob.progress}%` }}
                    />
                  </div>
                </div>
                <div className="max-h-40 overflow-y-auto rounded-lg bg-[#0b1220] p-2.5 font-mono text-[11px] text-slate-200">
                  {(selectedJob.logs || []).map((line, i) => (
                    <div key={i}>{line}</div>
                  ))}
                </div>
                {(selectedJob.status === "queued" || selectedJob.status === "running") && (
                  <Button
                    size="sm"
                    variant="danger"
                    className="w-full"
                    onClick={() => handleCancel(selectedJob.id)}
                  >
                    <XCircle className="size-3.5" /> Cancel Job
                  </Button>
                )}
              </>
            ) : (
              <EmptyState
                icon={<Cpu className="size-5" />}
                title="No jobs queued"
                description="Start a training job to track progress and worker logs."
              />
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Training Jobs History</CardTitle>
          <CardDescription>Jobs tracked in public.neon_training_jobs</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          {jobs.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-100 bg-slate-50 text-[11px] uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5">Job ID</th>
                    <th className="px-4 py-2.5">Mode</th>
                    <th className="px-4 py-2.5">Epochs / Batch</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5">Progress</th>
                    <th className="px-4 py-2.5">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {jobs.map((j) => (
                    <tr
                      key={j.id}
                      onClick={() => setSelectedJob(j)}
                      className="cursor-pointer transition-colors hover:bg-slate-50"
                    >
                      <td className="px-4 py-2.5 font-mono text-[11px]">{j.id.slice(0, 8)}…</td>
                      <td className="px-4 py-2.5 capitalize">{j.classification_mode}</td>
                      <td className="px-4 py-2.5 font-mono">
                        {j.epochs} / {j.batch_size}
                      </td>
                      <td className="px-4 py-2.5">
                        <Badge
                          variant={
                            j.status === "completed"
                              ? "success"
                              : j.status === "failed"
                                ? "danger"
                                : "info"
                          }
                        >
                          {j.status}
                        </Badge>
                      </td>
                      <td className="px-4 py-2.5 font-mono">{j.progress}%</td>
                      <td className="px-4 py-2.5 text-slate-500">{formatDateTime(j.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6">
              <EmptyState
                icon={<Cpu className="size-5" />}
                title="No training jobs yet"
                description="Queue a training job above to monitor background execution."
              />
            </div>
          )}
        </CardContent>
      </Card>
    </PageTransition>
  );
}
