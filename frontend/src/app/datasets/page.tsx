"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { CheckCircle2, Database, RefreshCw, Search, Trash2, UploadCloud } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import type { DatasetRecord, PreprocessingResponse } from "@/lib/types";
import { formatBytes, formatDateTime } from "@/lib/utils";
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

export default function DatasetsPage() {
  const { user, loading: authLoading } = useAuth();
  const { toast } = useToast();
  const [datasets, setDatasets] = useState<DatasetRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState("");
  const [uploading, setUploading] = useState(false);
  const [prepResult, setPrepResult] = useState<PreprocessingResponse | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DatasetRecord | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadDatasets = useCallback(async () => {
    setLoading(true);
    try {
      const list = await api.listDatasets();
      setDatasets(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load datasets.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!authLoading && user) void loadDatasets();
  }, [authLoading, user, loadDatasets]);

  const filtered = useMemo(() => {
    return datasets.filter((d) => {
      const matchesSearch =
        d.dataset_name.toLowerCase().includes(search.toLowerCase()) ||
        d.id.toLowerCase().includes(search.toLowerCase());
      const matchesStatus = statusFilter === "all" || d.validation_status === statusFilter;
      return matchesSearch && matchesStatus;
    });
  }, [datasets, search, statusFilter]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) return;
    setUploading(true);
    setError(null);
    try {
      const created = await api.uploadDataset(selectedFile, datasetName || undefined);
      toast({
        title: "Dataset Registered",
        description: `"${created.dataset_name}" (${created.total_samples?.toLocaleString()} samples) validated in Neon.`,
        variant: "success",
      });
      setSelectedFile(null);
      setDatasetName("");
      await loadDatasets();
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Dataset upload failed.";
      setError(msg);
      toast({ title: "Upload Failed", description: msg, variant: "error" });
    } finally {
      setUploading(false);
    }
  };

  const handleValidate = async (datasetId: string) => {
    try {
      await api.validateDataset(datasetId);
      toast({ title: "Validation Passed", description: "Dataset structure verified.", variant: "success" });
      await loadDatasets();
    } catch (err) {
      toast({
        title: "Validation Failed",
        description: err instanceof Error ? err.message : "Validation failed.",
        variant: "error",
      });
    }
  };

  const handlePreprocessPreview = async (datasetId: string) => {
    try {
      const res = await api.preprocessDataset(datasetId, {
        classification_mode: "binary",
        use_group_split: true,
      });
      setPrepResult(res);
      toast({
        title: "Preprocessing Complete",
        description: `Train ${res.train_samples} / Val ${res.val_samples} / Test ${res.test_samples}`,
        variant: "info",
      });
    } catch (err) {
      toast({
        title: "Preprocessing Failed",
        description: err instanceof Error ? err.message : "Preprocessing failed.",
        variant: "error",
      });
    }
  };

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.deleteDataset(deleteTarget.id);
      toast({
        title: "Dataset Deleted",
        description: `Removed "${deleteTarget.dataset_name}".`,
        variant: "info",
      });
      setDeleteTarget(null);
      await loadDatasets();
    } catch (err) {
      toast({
        title: "Delete Failed",
        description: err instanceof Error ? err.message : "Delete failed.",
        variant: "error",
      });
    }
  };

  return (
    <PageTransition>
      {error && <AlertBanner variant="danger" message={error} />}

      <Card>
        <CardHeader>
          <CardTitle>Upload EEG Dataset (CSV / EDF)</CardTitle>
          <CardDescription>
            Files are validated for 178 EEG features, missing values, and numeric integrity before registration in Neon.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleUpload} className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">
                Dataset Name (optional)
              </label>
              <input
                type="text"
                value={datasetName}
                onChange={(e) => setDatasetName(e.target.value)}
                placeholder="e.g. Clinical Cohort EEG"
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs focus:border-teal-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-medium text-slate-700">
                CSV or EDF File
              </label>
              <input
                type="file"
                accept=".csv,.edf"
                onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
                className="w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs"
              />
            </div>

            <div className="flex items-end">
              <Button type="submit" disabled={!selectedFile || uploading} className="w-full">
                <UploadCloud className="size-4" />
                {uploading ? "Validating & Uploading..." : "Upload & Validate"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {prepResult && (
        <AlertBanner
          variant="info"
          title={`Preprocessing Preview (${prepResult.split_strategy})`}
          message={`Train: ${prepResult.train_samples} · Val: ${prepResult.val_samples} · Test: ${prepResult.test_samples} (${prepResult.classification_mode} mode). ${prepResult.leakage_warning || ""}`}
        />
      )}

      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle>Registered Neon Datasets</CardTitle>
            <CardDescription>Connected to public.neon_eeg_datasets</CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="absolute left-2.5 top-2 size-3.5 text-slate-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search datasets..."
                className="rounded-lg border border-slate-200 py-1.5 pl-8 pr-3 text-xs focus:border-teal-500 focus:outline-none"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs focus:border-teal-500 focus:outline-none"
            >
              <option value="all">All Statuses</option>
              <option value="valid">Valid</option>
              <option value="pending">Pending</option>
              <option value="invalid">Invalid</option>
            </select>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          {loading ? (
            <div className="p-6 text-xs text-slate-500">Loading datasets from Neon...</div>
          ) : filtered.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-100 bg-slate-50 text-[11px] uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-3">Dataset</th>
                    <th className="px-4 py-3">Format / Size</th>
                    <th className="px-4 py-3">Samples × Features</th>
                    <th className="px-4 py-3">Status</th>
                    <th className="px-4 py-3">Created</th>
                    <th className="px-4 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filtered.map((ds) => (
                    <tr key={ds.id} className="transition-colors hover:bg-slate-50/70">
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-900">{ds.dataset_name}</p>
                        <p className="font-mono text-[10px] text-slate-400">{ds.id}</p>
                      </td>
                      <td className="px-4 py-3">
                        <span className="uppercase">{ds.file_format}</span> ·{" "}
                        {formatBytes(ds.file_size)}
                      </td>
                      <td className="px-4 py-3 font-mono">
                        {ds.total_samples?.toLocaleString() || "—"} × {ds.feature_count || "—"}
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant={ds.validation_status === "valid" ? "success" : "warning"}>
                          <CheckCircle2 className="size-3" />
                          {ds.validation_status}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-slate-500">{formatDateTime(ds.created_at)}</td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          <Button size="sm" variant="outline" onClick={() => handleValidate(ds.id)}>
                            <RefreshCw className="size-3" /> Validate
                          </Button>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => handlePreprocessPreview(ds.id)}
                          >
                            Preprocess
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => setDeleteTarget(ds)}
                            aria-label={`Delete ${ds.dataset_name}`}
                          >
                            <Trash2 className="size-3.5 text-rose-600" />
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-6">
              <EmptyState
                icon={<Database className="size-5" />}
                title="No matching datasets"
                description="Upload an EEG CSV/EDF dataset above or clear your search filters."
              />
            </div>
          )}
        </CardContent>
      </Card>

      {deleteTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4 backdrop-blur-xs">
          <Card className="w-full max-w-md shadow-xl">
            <CardHeader>
              <CardTitle>Confirm Dataset Deletion</CardTitle>
              <CardDescription>
                Are you sure you want to delete &ldquo;{deleteTarget.dataset_name}&rdquo;? This action cannot be undone.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex justify-end gap-2">
              <Button variant="outline" onClick={() => setDeleteTarget(null)}>
                Cancel
              </Button>
              <Button variant="danger" onClick={handleConfirmDelete}>
                Delete Dataset
              </Button>
            </CardContent>
          </Card>
        </div>
      )}
    </PageTransition>
  );
}
