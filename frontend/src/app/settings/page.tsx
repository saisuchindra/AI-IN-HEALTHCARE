"use client";

import { useEffect, useState } from "react";
import { ShieldCheck, User } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import type { HealthResponse } from "@/lib/types";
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

export default function SettingsPage() {
  const { user, signIn } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [email, setEmail] = useState(user?.email || "researcher@neuroseize.ai");
  const [adminSecret, setAdminSecret] = useState("");
  const [statusMsg, setStatusMsg] = useState<{ type: "success" | "danger"; text: string } | null>(null);

  useEffect(() => {
    api.getHealth().then(setHealth).catch(() => setHealth(null));
  }, []);

  const handleRoleSwitch = async (role: "user" | "admin") => {
    try {
      await signIn(email, role, role === "admin" ? adminSecret : undefined);
      setStatusMsg({ type: "success", text: `Active JWT session updated to role "${role}".` });
    } catch (err) {
      setStatusMsg({
        type: "danger",
        text: err instanceof Error ? err.message : "Failed to switch role.",
      });
    }
  };

  return (
    <div className="space-y-6">
      {statusMsg && <AlertBanner variant={statusMsg.type} message={statusMsg.text} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <User className="size-4 text-sky-600" /> Profile &amp; Session Role
            </CardTitle>
            <CardDescription>
              Manage your authenticated JWT session against FastAPI
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div className="flex justify-between">
              <span className="text-slate-500">User ID</span>
              <span className="font-mono font-medium">{user?.id || "—"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Current Role</span>
              <Badge variant={user?.role === "admin" ? "info" : "neutral"}>
                {user?.role || "guest"}
              </Badge>
            </div>
            <div>
              <label className="mb-1 block font-medium text-slate-700">Session Email</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block font-medium text-slate-700">
                Admin Access Key (required for Admin role)
              </label>
              <input
                type="password"
                value={adminSecret}
                onChange={(e) => setAdminSecret(e.target.value)}
                placeholder="Enter ADMIN_ACCESS_KEY..."
                className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" onClick={() => void handleRoleSwitch("user")}>
                Sign in as Researcher (user)
              </Button>
              <Button size="sm" variant="primary" onClick={() => void handleRoleSwitch("admin")}>
                <ShieldCheck className="size-3.5" /> Sign in as Admin
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Backend &amp; Neon Database Status</CardTitle>
            <CardDescription>Live health check from GET /api/health</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="flex justify-between">
              <span className="text-slate-500">API Status</span>
              <Badge variant={health?.status === "healthy" ? "success" : "danger"}>
                {health?.status || "unreachable"}
              </Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Neon Postgres</span>
              <Badge variant={health?.neon_postgres?.connected ? "success" : "warning"}>
                {health?.neon_postgres?.connected
                  ? `Connected (${health.neon_postgres.database})`
                  : "Disconnected"}
              </Badge>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-500">Neon Branch</span>
              <span className="font-mono">{health?.neon_postgres?.branch || "—"}</span>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
