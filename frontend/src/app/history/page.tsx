"use client";

import { useEffect, useMemo, useState } from "react";
import {
  createColumnHelper,
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type SortingState,
} from "@tanstack/react-table";
import { ArrowUpDown, History, Search } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import type { PredictionHistoryRecord } from "@/lib/types";
import { formatDateTime, formatPercent } from "@/lib/utils";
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

const colHelper = createColumnHelper<PredictionHistoryRecord>();

export default function PredictionHistoryPage() {
  const { user, loading: authLoading } = useAuth();
  const [records, setRecords] = useState<PredictionHistoryRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [globalFilter, setGlobalFilter] = useState("");
  const [classFilter, setClassFilter] = useState("all");
  const [sorting, setSorting] = useState<SortingState>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (authLoading || !user) return;
    setLoading(true);
    api
      .getPredictionHistory()
      .then(setRecords)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load history."))
      .finally(() => setLoading(false));
  }, [authLoading, user]);

  const filteredRecords = useMemo(() => {
    if (classFilter === "all") return records;
    return records.filter((r) => String(r.predicted_class) === classFilter);
  }, [records, classFilter]);

  const columns = useMemo(
    () => [
      colHelper.accessor("id", {
        header: "Prediction ID",
        cell: (info) => (
          <span className="font-mono text-[11px] text-slate-600">{info.getValue().slice(0, 8)}…</span>
        ),
      }),
      colHelper.accessor("model_id", {
        header: "Model ID",
        cell: (info) => (
          <span className="font-mono text-[11px] text-slate-600">{info.getValue().slice(0, 8)}…</span>
        ),
      }),
      colHelper.accessor("predicted_class", {
        header: "Predicted Class",
        cell: (info) => (
          <Badge variant={info.getValue() === 1 ? "danger" : "success"}>
            {info.getValue() === 1 ? "Seizure-related (1)" : "Non-seizure (0)"}
          </Badge>
        ),
      }),
      colHelper.accessor("actual_class", {
        header: "Actual Class",
        cell: (info) => {
          const v = info.getValue();
          return <span className="font-mono">{v !== null && v !== undefined ? v : "—"}</span>;
        },
      }),
      colHelper.accessor("confidence", {
        header: "Confidence",
        cell: (info) => (
          <span className="font-mono font-semibold text-slate-900">
            {formatPercent(info.getValue())}
          </span>
        ),
      }),
      colHelper.accessor("created_at", {
        header: "Timestamp",
        cell: (info) => (
          <span className="text-slate-500">{formatDateTime(info.getValue())}</span>
        ),
      }),
    ],
    [],
  );

  const table = useReactTable({
    data: filteredRecords,
    columns,
    state: { sorting, globalFilter },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize: 10 } },
  });

  return (
    <PageTransition>
      {error && <AlertBanner variant="danger" message={error} />}

      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle>Prediction History (Neon PostgreSQL)</CardTitle>
            <CardDescription>
              Showing {filteredRecords.length} persisted classification records
            </CardDescription>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="absolute left-2.5 top-2 size-3.5 text-slate-400" />
              <input
                type="text"
                value={globalFilter}
                onChange={(e) => setGlobalFilter(e.target.value)}
                placeholder="Search IDs..."
                className="rounded-lg border border-slate-200 py-1.5 pl-8 pr-3 text-xs focus:border-teal-500 focus:outline-none"
              />
            </div>
            <select
              value={classFilter}
              onChange={(e) => setClassFilter(e.target.value)}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs focus:border-teal-500 focus:outline-none"
            >
              <option value="all">All Classes</option>
              <option value="1">Seizure-related (1)</option>
              <option value="0">Non-seizure (0)</option>
            </select>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          {loading ? (
            <div className="p-6 text-xs text-slate-500">Loading prediction history...</div>
          ) : filteredRecords.length > 0 ? (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-100 bg-slate-50 text-[11px] uppercase text-slate-500">
                    {table.getHeaderGroups().map((hg) => (
                      <tr key={hg.id}>
                        {hg.headers.map((header) => (
                          <th
                            key={header.id}
                            onClick={header.column.getToggleSortingHandler()}
                            className="cursor-pointer px-4 py-3 select-none"
                          >
                            <div className="inline-flex items-center gap-1">
                              {flexRender(header.column.columnDef.header, header.getContext())}
                              <ArrowUpDown className="size-3 text-slate-400" />
                            </div>
                          </th>
                        ))}
                      </tr>
                    ))}
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {table.getRowModel().rows.map((row) => (
                      <tr key={row.id} className="transition-colors hover:bg-slate-50/70">
                        {row.getVisibleCells().map((cell) => (
                          <td key={cell.id} className="px-4 py-2.5">
                            {flexRender(cell.column.columnDef.cell, cell.getContext())}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="flex items-center justify-between border-t border-slate-100 px-4 py-3 text-xs text-slate-500">
                <span>
                  Page {table.getState().pagination.pageIndex + 1} of {table.getPageCount()}
                </span>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={!table.getCanPreviousPage()}
                    onClick={() => table.previousPage()}
                  >
                    Previous
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={!table.getCanNextPage()}
                    onClick={() => table.nextPage()}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          ) : (
            <div className="p-6">
              <EmptyState
                icon={<History className="size-5" />}
                title="No prediction history"
                description="Run a single or batch prediction to populate history."
              />
            </div>
          )}
        </CardContent>
      </Card>
    </PageTransition>
  );
}
