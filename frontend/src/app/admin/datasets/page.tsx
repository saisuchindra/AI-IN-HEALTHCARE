"use client";

import { useEffect, useState } from "react";
import { ShieldAlert, ShieldCheck } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { api, ApiError } from "@/lib/api";
import type { DatasetRecord } from "@/lib/types";
import { formatBytes, formatDateTime } from "@/lib/utils";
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

export default function AdminDatasetsPage() {
  const { user, loading: authLoading, signIn } = useAuth();
  const [datasets, setDatasets] = useState<DatasetRecord[]>([]);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (authLoading || !user) return;
    setForbidden(false);
    setError(null);
    api
      .getAdminDatasets()
      .then(setDatasets)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 403) setForbidden(true);
        else setError(err instanceof Error ? err.message : "Failed to load admin datasets.");
      });
  }, [authLoading, user]);

  if (forbidden) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-amber-800">
            <ShieldAlert className="size-5 text-amber-600" /> Admin Access Required (HTTP 403)
          </CardTitle>
        </CardHeader>
        <CardContent>
          <Button
            onClick={() => {
              const key = window.prompt("Enter Administrator Access Key:");
              if (key) void signIn(user?.email || "admin@neuroseize.ai", "admin", key);
            }}
          >
            <ShieldCheck className="size-4" /> Authenticate as Administrator
          </Button>
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      {error && <AlertBanner variant="danger" message={error} />}
      <Card>
        <CardHeader>
          <CardTitle>Dataset Administration (All Users)</CardTitle>
          <CardDescription>Metadata only; raw EEG arrays are excluded.</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-100 bg-slate-50 text-[11px] uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Dataset</th>
                  <th className="px-4 py-3">Owner</th>
                  <th className="px-4 py-3">Size</th>
                  <th className="px-4 py-3">Samples</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {datasets.map((d) => (
                  <tr key={d.id}>
                    <td className="px-4 py-2.5 font-medium">{d.dataset_name}</td>
                    <td className="px-4 py-2.5 font-mono text-[11px]">{d.user_id}</td>
                    <td className="px-4 py-2.5">{formatBytes(d.file_size)}</td>
                    <td className="px-4 py-2.5 font-mono">{d.total_samples?.toLocaleString()}</td>
                    <td className="px-4 py-2.5">
                      <Badge variant="success">{d.validation_status}</Badge>
                    </td>
                    <td className="px-4 py-2.5 text-slate-500">{formatDateTime(d.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
