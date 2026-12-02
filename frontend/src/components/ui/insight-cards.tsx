"use client";

import { motion } from "framer-motion";
import { Sparkles, TrendingDown, TrendingUp } from "lucide-react";
import { cn } from "@/lib/utils";

const KEYFRAMES = `
@keyframes su-grow { from { opacity: 0.4; transform: scaleY(0.2) } to { opacity: 1; transform: none } }
`;

export interface Insight {
  id: string;
  label: string;
  value: string;
  change?: number;
  spark?: number[];
  note?: string;
}

export type InsightCardsVariant = "Grid" | "Row";

export interface InsightCardsProps {
  insights: Insight[];
  variant?: InsightCardsVariant;
  className?: string;
}

/**
 * Adapted from 21st.dev Insight Cards (id: 29167) by arihantcodes_1f7b8c4d,
 * refined with Framer Motion micro-interactions for clinical telemetry KPIs.
 */
export function InsightCards({
  insights,
  variant = "Grid",
  className,
}: InsightCardsProps) {
  return (
    <div
      className={cn(
        "w-full gap-3.5",
        variant === "Grid"
          ? "grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6"
          : "flex flex-col",
        className,
      )}
    >
      <style dangerouslySetInnerHTML={{ __html: KEYFRAMES }} />
      {insights.map((insight, idx) => {
        const positive = (insight.change ?? 0) >= 0;
        return (
          <motion.div
            key={insight.id}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.2, delay: idx * 0.03, ease: [0.22, 1, 0.36, 1] }}
            className="group rounded-xl border border-slate-200/90 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.03)] transition-all duration-150 hover:border-teal-500/40 hover:shadow-[0_4px_12px_rgba(15,23,42,0.04)]"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="truncate text-[11px] font-medium uppercase tracking-wider text-slate-500">
                  {insight.label}
                </p>
                <p className="mt-1.5 font-mono text-[22px] font-semibold tabular-nums tracking-tight text-slate-900">
                  {insight.value}
                </p>
              </div>
              {insight.spark && insight.spark.length > 0 && (
                <span aria-hidden className="flex h-8 items-end gap-[2px]">
                  {insight.spark.map((point, index) => (
                    <span
                      key={index}
                      className={cn(
                        "w-[3px] origin-bottom rounded-sm transition-[height] duration-500 ease-[cubic-bezier(0.23,1,0.32,1)] motion-safe:animate-[su-grow_400ms_cubic-bezier(0.23,1,0.32,1)_both]",
                        index === insight.spark!.length - 1
                          ? "bg-teal-600"
                          : "bg-slate-200 group-hover:bg-slate-300",
                      )}
                      style={{
                        height: `${Math.max(12, Math.min(100, point))}%`,
                        animationDelay: `${index * 30}ms`,
                      }}
                    />
                  ))}
                </span>
              )}
            </div>

            {insight.change !== undefined && (
              <p
                className={cn(
                  "mt-1.5 flex items-center gap-1 font-mono text-[11px] tabular-nums",
                  positive ? "text-emerald-600" : "text-rose-600",
                )}
              >
                {positive ? (
                  <TrendingUp className="size-3" />
                ) : (
                  <TrendingDown className="size-3" />
                )}
                {positive ? "+" : ""}
                {insight.change}%
              </p>
            )}

            {insight.note && (
              <p className="mt-2.5 flex items-start gap-1.5 border-t border-slate-100 pt-2 text-[11px] leading-snug text-slate-500">
                <Sparkles className="mt-0.5 size-3 shrink-0 text-teal-600" />
                <span className="truncate">{insight.note}</span>
              </p>
            )}
          </motion.div>
        );
      })}
    </div>
  );
}
