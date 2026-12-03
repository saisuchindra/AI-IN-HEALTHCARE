"use client";

import { useEffect, useState } from "react";
import { ShieldAlert, ShieldCheck } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { api, ApiError } from "@/lib/api";
import type { ModelRecord } from "@/lib/types";
import { formatDateTime, formatPercent } from "@/lib/utils";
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

export default function AdminModelsPage() {
  const { user, loading: authLoading, signIn } = useAuth();
  const [models, setModels] = useState<ModelRecord[]>([]);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (authLoading || !user) return;
    setForbidden(false);
    setError(null);
    api
      .getAdminModels()
      .then(setModels)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 403) setForbidden(true);
        else setError(err instanceof Error ? err.message : "Failed to load admin models.");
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
          <CardTitle>Model Registry Administration</CardTitle>
          <CardDescription>All trained LSTM models across Neon PostgreSQL</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-100 bg-slate-50 text-[11px] uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Model</th>
                  <th className="px-4 py-3">Version</th>
                  <th className="px-4 py-3">Mode</th>
                  <th className="px-4 py-3">Accuracy</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {models.map((m) => (
                  <tr key={m.id}>
                    <td className="px-4 py-2.5 font-medium">{m.model_name}</td>
                    <td className="px-4 py-2.5 font-mono">v{m.model_version}</td>
                    <td className="px-4 py-2.5 capitalize">{m.classification_mode}</td>
                    <td className="px-4 py-2.5 font-mono">
                      {formatPercent(m.evaluation_metrics?.accuracy)}
                    </td>
                    <td className="px-4 py-2.5">
                      <Badge variant={m.is_active ? "success" : "neutral"}>
                        {m.is_active ? "Active" : "Archived"}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-slate-500">{formatDateTime(m.created_at)}</td>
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
