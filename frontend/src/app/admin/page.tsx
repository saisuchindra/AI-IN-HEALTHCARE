"use client";

import { useEffect, useState } from "react";
import { ShieldAlert, ShieldCheck } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { api, ApiError } from "@/lib/api";
import type { AdminDashboardResponse } from "@/lib/types";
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

export default function AdminDashboardPage() {
  const { user, loading: authLoading, signIn } = useAuth();
  const [data, setData] = useState<AdminDashboardResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);

  const loadAdmin = () => {
    setError(null);
    setForbidden(false);
    api
      .getAdminDashboard()
      .then(setData)
      .catch((err) => {
        if (err instanceof ApiError && err.status === 403) {
          setForbidden(true);
        } else {
          setError(err instanceof Error ? err.message : "Failed to load admin dashboard.");
        }
      });
  };

  useEffect(() => {
    if (!authLoading && user) loadAdmin();
  }, [authLoading, user]);

  if (forbidden) {
    return (
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-amber-800">
            <ShieldAlert className="size-5 text-amber-600" /> Administrator Authorization Required
          </CardTitle>
          <CardDescription>
            The backend rejected this request (HTTP 403) because your current JWT role is &ldquo;{user?.role}&rdquo;.
          </CardDescription>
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

      {data && (
        <>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
            {[
              { label: "Total Datasets", value: data.summary.total_datasets },
              { label: "Total Models", value: data.summary.total_models },
              { label: "Total Predictions", value: data.summary.total_predictions },
              { label: "Training Jobs", value: data.summary.total_training_jobs },
              { label: "Running Jobs", value: data.summary.running_training_jobs },
              { label: "Failed Jobs", value: data.summary.failed_training_jobs },
            ].map((stat) => (
              <Card key={stat.label}>
                <CardContent className="p-4">
                  <p className="text-[11px] font-medium text-slate-500">{stat.label}</p>
                  <p className="mt-1 font-mono text-2xl font-semibold text-slate-900">
                    {stat.value}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>

          <Card>
            <CardHeader>
              <CardTitle>System &amp; Database Governance</CardTitle>
              <CardDescription>Verified via FastAPI require_admin middleware</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap items-center gap-4 text-xs">
              <div>
                Database:{" "}
                <Badge variant={data.database?.connected ? "success" : "danger"}>
                  {data.database?.connected
                    ? `Neon ${data.database.database} (${data.database.branch})`
                    : "Disconnected"}
                </Badge>
              </div>
              <div>
                Admin User: <span className="font-mono font-medium">{user?.email}</span>
              </div>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
