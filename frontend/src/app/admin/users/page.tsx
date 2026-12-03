"use client";

import { useEffect, useState } from "react";
import { ShieldAlert, ShieldCheck } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { api, ApiError } from "@/lib/api";
import type { TrainingJobRecord } from "@/lib/types";
import { formatDateTime } from "@/lib/utils";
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

export default function AdminUsersPage() {
  const { user, loading: authLoading, signIn } = useAuth();
  const [jobs, setJobs] = useState<TrainingJobRecord[]>([]);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (authLoading || !user) return;
    setForbidden(false);
    setError(null);
    api
      .getAdminTrainingJobs()
      .then(setJobs)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 403) setForbidden(true);
        else setError(err instanceof Error ? err.message : "Failed to load training jobs.");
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
          <CardTitle>User &amp; Background Training Operations</CardTitle>
          <CardDescription>Active session &amp; system-wide training job queue</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 text-xs">
          <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
            Active Admin: <span className="font-mono font-semibold">{user?.id}</span> ({user?.email})
          </div>
          {jobs.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-100 bg-slate-50 text-[11px] uppercase text-slate-500">
                  <tr>
                    <th className="px-4 py-2.5">Job ID</th>
                    <th className="px-4 py-2.5">User</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5">Progress</th>
                    <th className="px-4 py-2.5">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {jobs.map((j) => (
                    <tr key={j.id}>
                      <td className="px-4 py-2.5 font-mono text-[11px]">{j.id.slice(0, 8)}…</td>
                      <td className="px-4 py-2.5 font-mono text-[11px]">{j.user_id}</td>
                      <td className="px-4 py-2.5">
                        <Badge variant="info">{j.status}</Badge>
                      </td>
                      <td className="px-4 py-2.5 font-mono">{j.progress}%</td>
                      <td className="px-4 py-2.5 text-slate-500">{formatDateTime(j.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-slate-500">No background training jobs recorded yet.</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
