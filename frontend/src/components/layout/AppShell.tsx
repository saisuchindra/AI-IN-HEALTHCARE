"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  BarChart3,
  Bell,
  BrainCircuit,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Database,
  FileSpreadsheet,
  History,
  LayoutDashboard,
  Menu,
  Search,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  UserCheck,
  X,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useToast } from "@/components/ui/toast";
import { api } from "@/lib/api";
import type { HealthResponse } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/primitives";

interface NavItem {
  href: string;
  label: string;
  subtitle?: string;
  icon: React.ComponentType<{ className?: string }>;
}

const PRIMARY_NAV: NavItem[] = [
  { href: "/", label: "Overview", subtitle: "Clinical & ML telemetry", icon: LayoutDashboard },
  { href: "/eeg-analysis", label: "EEG Analysis", subtitle: "178-point waveform lab", icon: Activity },
  { href: "/datasets", label: "Dataset Management", subtitle: "Upload & validation", icon: Database },
  { href: "/training", label: "Model Training", subtitle: "LSTM job orchestrator", icon: Cpu },
  { href: "/performance", label: "Model Performance", subtitle: "Test-set evaluation", icon: BarChart3 },
  { href: "/predictions", label: "Prediction Analysis", subtitle: "Single & batch inference", icon: Sparkles },
  { href: "/history", label: "Prediction History", subtitle: "Neon audit records", icon: History },
  { href: "/settings", label: "Settings", subtitle: "Session & diagnostics", icon: Settings },
];

const ADMIN_NAV: NavItem[] = [
  { href: "/admin", label: "Admin Dashboard", icon: ShieldCheck },
  { href: "/admin/datasets", label: "Dataset Administration", icon: FileSpreadsheet },
  { href: "/admin/models", label: "Model Management", icon: BrainCircuit },
  { href: "/admin/users", label: "User & System", icon: UserCheck },
];

/**
 * Redesigned clinical SaaS shell adapted from 21st.dev Dashboard Shell (id: 43212)
 * by isaiahbjork, featuring smooth Framer Motion sidebar/drawer transitions.
 */
export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const { user, signIn } = useAuth();
  const { toast } = useToast();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [notifOpen, setNotifOpen] = useState(false);
  const [roleSwitching, setRoleSwitching] = useState(false);

  useEffect(() => {
    setMobileOpen(false);
    setNotifOpen(false);
  }, [pathname]);

  useEffect(() => {
    api
      .getHealth()
      .then(setHealth)
      .catch(() => setHealth(null));
  }, []);

  const currentMeta = useMemo(() => {
    const all = [...PRIMARY_NAV, ...ADMIN_NAV];
    const match = all.find((item) => item.href === pathname);
    return {
      title: match?.label || "NeuroSeize AI",
      subtitle:
        match?.subtitle ||
        "Experimental EEG seizure classification & LSTM research workspace",
    };
  }, [pathname]);

  const handleToggleRole = async () => {
    if (!user || roleSwitching) return;
    setRoleSwitching(true);
    try {
      const nextRole = user.role === "admin" ? "user" : "admin";
      let adminSecret: string | undefined;
      if (nextRole === "admin") {
        const entered = window.prompt("Enter Administrator Access Key:");
        if (!entered) {
          setRoleSwitching(false);
          return;
        }
        adminSecret = entered;
      }
      await signIn(user.email, nextRole, adminSecret);
      toast({
        title: `Switched to ${nextRole === "admin" ? "Administrator" : "Researcher"}`,
        description: `Active JWT session updated to role "${nextRole}".`,
        variant: "info",
      });
    } catch (err) {
      toast({
        title: "Role Switch Denied",
        description: err instanceof Error ? err.message : "Invalid administrator access key.",
        variant: "error",
      });
    } finally {
      setRoleSwitching(false);
    }
  };

  const renderNavLinks = (items: NavItem[], isMobile = false) =>
    items.map((item) => {
      const Icon = item.icon;
      const active = pathname === item.href;
      return (
        <Link
          key={item.href}
          href={item.href}
          className={cn(
            "group relative flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition-all duration-150",
            active
              ? "bg-white/[0.08] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.06)]"
              : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100",
            collapsed && !isMobile && "justify-center px-2",
          )}
          title={collapsed && !isMobile ? item.label : undefined}
        >
          {active && (
            <span className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r-full bg-teal-400" />
          )}
          <Icon
            className={cn(
              "size-4 shrink-0 transition-colors",
              active ? "text-teal-400" : "text-slate-400 group-hover:text-slate-200",
            )}
          />
          {(!collapsed || isMobile) && <span className="truncate">{item.label}</span>}
        </Link>
      );
    });

  return (
    <div className="flex min-h-screen bg-[#f6f8fb] text-slate-900">
      {/* Desktop Sidebar */}
      <motion.aside
        initial={false}
        animate={{ width: collapsed ? 76 : 260 }}
        transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
        className="hidden shrink-0 flex-col border-r border-slate-800/80 bg-[#0b1220] text-slate-100 lg:flex"
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-800/80 px-4">
          <Link href="/" className="flex items-center gap-3 overflow-hidden">
            <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-teal-500/15 text-teal-400 ring-1 ring-teal-400/30">
              <BrainCircuit className="size-4" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <p className="truncate text-[13.5px] font-semibold tracking-tight text-white">
                  NeuroSeize AI
                </p>
                <p className="truncate text-[10px] font-medium uppercase tracking-widest text-slate-400">
                  Clinical EEG Lab
                </p>
              </div>
            )}
          </Link>
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="rounded-md p-1.5 text-slate-400 transition-colors hover:bg-slate-800 hover:text-white"
          >
            {collapsed ? <ChevronRight className="size-4" /> : <ChevronLeft className="size-4" />}
          </button>
        </div>

        <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-5">
          <div className="space-y-1">
            {!collapsed && (
              <p className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
                Workspace
              </p>
            )}
            {renderNavLinks(PRIMARY_NAV)}
          </div>

          <div className="space-y-1 border-t border-slate-800/80 pt-4">
            {!collapsed && (
              <p className="px-3 pb-1.5 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
                Administration
              </p>
            )}
            {renderNavLinks(ADMIN_NAV)}
          </div>
        </nav>

        {/* Bottom Neon Connection & Profile Status */}
        <div className="border-t border-slate-800/80 p-3 space-y-2">
          <div
            className={cn(
              "flex items-center gap-2.5 rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-2",
              collapsed && "justify-center px-1",
            )}
          >
            <span
              className={cn(
                "size-2 shrink-0 rounded-full",
                health?.neon_postgres?.connected
                  ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.6)]"
                  : "bg-amber-400",
              )}
            />
            {!collapsed && (
              <div className="min-w-0">
                <p className="truncate text-[11px] font-medium text-slate-200">
                  Neon {health?.neon_postgres?.database || "Postgres"}
                </p>
                <p className="truncate text-[10px] text-slate-400">
                  {health?.neon_postgres?.connected
                    ? `Branch: ${health.neon_postgres.branch || "production"}`
                    : "Connecting..."}
                </p>
              </div>
            )}
          </div>
        </div>
      </motion.aside>

      {/* Mobile Navigation Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.18 }}
              className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs"
              onClick={() => setMobileOpen(false)}
            />
            <motion.aside
              initial={{ x: -280 }}
              animate={{ x: 0 }}
              exit={{ x: -280 }}
              transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
              className="relative z-10 flex w-72 max-w-[85vw] flex-col bg-[#0b1220] text-slate-100 shadow-2xl"
            >
              <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
                <div className="flex items-center gap-2.5">
                  <div className="flex size-8 items-center justify-center rounded-lg bg-teal-500/15 text-teal-400">
                    <BrainCircuit className="size-4" />
                  </div>
                  <span className="text-sm font-semibold text-white">NeuroSeize AI</span>
                </div>
                <button
                  type="button"
                  onClick={() => setMobileOpen(false)}
                  aria-label="Close navigation menu"
                  className="rounded-md p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
                >
                  <X className="size-5" />
                </button>
              </div>
              <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-4">
                <div className="space-y-1">{renderNavLinks(PRIMARY_NAV, true)}</div>
                <div className="space-y-1 border-t border-slate-800 pt-4">
                  <p className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
                    Administration
                  </p>
                  {renderNavLinks(ADMIN_NAV, true)}
                </div>
              </nav>
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Navigation Header */}
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-4 border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur-md sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="rounded-lg border border-slate-200 p-2 text-slate-600 transition-colors hover:bg-slate-50 lg:hidden"
            >
              <Menu className="size-4" />
            </button>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="truncate text-[15px] font-semibold tracking-tight text-slate-900">
                  {currentMeta.title}
                </h1>
                <span className="hidden rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-medium text-slate-500 sm:inline-block">
                  v1.0
                </span>
              </div>
              <p className="hidden truncate text-[11px] text-slate-500 sm:block">
                {currentMeta.subtitle}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <Link
              href="/history"
              className="hidden items-center gap-2 rounded-lg border border-slate-200 bg-slate-50/70 px-3 py-1.5 text-xs text-slate-500 transition-colors hover:border-slate-300 hover:bg-white md:flex"
            >
              <Search className="size-3.5 text-slate-400" />
              <span>Search records...</span>
            </Link>

            <div className="relative">
              <button
                type="button"
                onClick={() => setNotifOpen((o) => !o)}
                aria-label="System notifications"
                className="relative rounded-lg border border-slate-200 bg-white p-2 text-slate-600 transition-colors hover:bg-slate-50"
              >
                <Bell className="size-4" />
                <span
                  className={cn(
                    "absolute right-1.5 top-1.5 size-1.5 rounded-full",
                    health?.neon_postgres?.connected ? "bg-teal-500" : "bg-amber-500",
                  )}
                />
              </button>
              <AnimatePresence>
                {notifOpen && (
                  <motion.div
                    initial={{ opacity: 0, y: 6, scale: 0.97 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, y: 4, scale: 0.97 }}
                    transition={{ duration: 0.15 }}
                    className="absolute right-0 mt-2 w-72 rounded-xl border border-slate-200 bg-white p-3.5 shadow-lg shadow-slate-900/5"
                  >
                    <p className="text-xs font-semibold text-slate-900">Telemetry Status</p>
                    <div className="mt-2 space-y-1.5 text-[11px]">
                      <div className="flex items-center justify-between">
                        <span className="text-slate-500">FastAPI Backend</span>
                        <Badge variant={health?.status === "healthy" ? "success" : "warning"}>
                          {health?.status || "checking"}
                        </Badge>
                      </div>
                      <div className="flex items-center justify-between">
                        <span className="text-slate-500">Neon Postgres</span>
                        <Badge variant={health?.neon_postgres?.connected ? "success" : "warning"}>
                          {health?.neon_postgres?.connected ? "Connected" : "Unavailable"}
                        </Badge>
                      </div>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            <button
              type="button"
              onClick={handleToggleRole}
              disabled={roleSwitching || !user}
              title="Click to toggle Researcher / Admin session role"
              className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:border-slate-300 hover:bg-slate-50"
            >
              <span className="flex size-6 items-center justify-center rounded-md bg-slate-900 text-[10px] font-semibold text-white">
                {user?.role === "admin" ? "AD" : "RS"}
              </span>
              <span className="hidden sm:inline">
                {user ? (user.role === "admin" ? "Admin" : "Researcher") : "Connecting"}
              </span>
              <Badge
                variant={user?.role === "admin" ? "info" : "neutral"}
                className="hidden md:inline-flex"
              >
                {user?.role || "guest"}
              </Badge>
            </button>
          </div>
        </header>

        {/* Compact Scientific Research Notice */}
        <div className="border-b border-amber-200/70 bg-amber-50/50 px-4 py-1.5 sm:px-6">
          <div className="mx-auto flex max-w-7xl items-center gap-2 text-[11px] text-amber-950/90">
            <ShieldAlert className="size-3.5 shrink-0 text-amber-600" />
            <span className="truncate sm:whitespace-normal">
              <strong>Experimental Research Platform:</strong> Performs EEG window classification on
              178-point segments. Not a clinical diagnostic device or prospective seizure forecasting
              system.
            </span>
          </div>
        </div>

        {/* Page Body */}
        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
