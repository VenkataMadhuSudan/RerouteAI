"use client";

import React, { useMemo, useState } from "react";
import {
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Filter,
  MinusCircle,
  PlusCircle,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Wrench,
} from "lucide-react";
import type { ItineraryComparisonDiff, ScheduledActivity } from "@/lib/types";
import { formatMinorCurrency, formatMinutesToTime } from "@/lib/currency";
import { DataProvenanceBadge, StatusBadge } from "@/components/ui/Badges";

type ChangeKind = "preserved" | "rescheduled" | "replaced" | "removed" | "added";

interface ReconciledRow {
  key: string;
  kind: ChangeKind;
  original?: ScheduledActivity;
  revised?: ScheduledActivity;
  reason?: string;
}

const KIND_STYLES: Record<
  ChangeKind,
  { label: string; badgeClass: string; borderClass: string; icon: React.ReactNode }
> = {
  preserved: {
    label: "Preserved",
    badgeClass: "bg-[#ECFDF5] text-[#065F46] border-emerald-200",
    borderClass: "border-emerald-200 bg-white",
    icon: <CheckCircle2 className="h-3.5 w-3.5 text-[#10B981]" aria-hidden="true" />,
  },
  rescheduled: {
    label: "Rescheduled",
    badgeClass: "bg-[#FFFBEB] text-[#92400E] border-amber-200",
    borderClass: "border-amber-200 bg-[#FFFBEB]/40",
    icon: <Clock className="h-3.5 w-3.5 text-[#F59E0B]" aria-hidden="true" />,
  },
  added: {
    label: "Added",
    badgeClass: "bg-blue-50 text-blue-800 border-blue-200",
    borderClass: "border-blue-200 bg-blue-50/30",
    icon: <PlusCircle className="h-3.5 w-3.5 text-blue-600" aria-hidden="true" />,
  },
  replaced: {
    label: "Replaced",
    badgeClass: "bg-purple-50 text-purple-800 border-purple-200",
    borderClass: "border-purple-200 bg-purple-50/30",
    icon: <RefreshCw className="h-3.5 w-3.5 text-purple-600" aria-hidden="true" />,
  },
  removed: {
    label: "Removed",
    badgeClass: "bg-[#FEF2F2] text-[#991B1B] border-red-200",
    borderClass: "border-red-200 bg-[#FEF2F2]/40",
    icon: <MinusCircle className="h-3.5 w-3.5 text-[#EF4444]" aria-hidden="true" />,
  },
};

function addDaysShort(startDateStr: string, dayOffset: number): string {
  const dt = new Date(`${startDateStr}T00:00:00Z`);
  if (Number.isNaN(dt.getTime())) return `Day ${dayOffset + 1}`;
  dt.setUTCDate(dt.getUTCDate() + dayOffset);
  return dt.toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
}

export function ItineraryComparisonView({
  comparison,
  originalActivities,
  revisedActivities,
  startDate,
  currency = "INR",
  emergencyReserveMinor = 0,
  solverStatus,
  solverRuntimeMs,
  recoveryStage,
  validationSummary,
  validationChecks = [],
  provenance = "simulated",
  selectedActivityId,
  onSelectActivity,
}: {
  comparison: ItineraryComparisonDiff;
  originalActivities: ScheduledActivity[];
  revisedActivities: ScheduledActivity[];
  startDate: string;
  currency?: string;
  emergencyReserveMinor?: number;
  solverStatus?: string | null;
  solverRuntimeMs?: number | null;
  recoveryStage?: string | null;
  validationSummary?: string | null;
  validationChecks?: string[];
  provenance?: string;
  selectedActivityId?: string | null;
  onSelectActivity?: (activityId: string) => void;
}) {
  const [changedOnly, setChangedOnly] = useState(false);
  const [showTech, setShowTech] = useState(false);

  const rows = useMemo<ReconciledRow[]>(() => {
    const origById = new Map<string, ScheduledActivity>();
    originalActivities.forEach((a) => {
      if (a.activity_id) origById.set(a.activity_id, a);
    });
    const revById = new Map<string, ScheduledActivity>();
    revisedActivities.forEach((a) => {
      if (a.activity_id) revById.set(a.activity_id, a);
    });

    const out: ReconciledRow[] = [];

    comparison.activities_preserved.forEach((id) => {
      out.push({
        key: `pres-${id}`,
        kind: "preserved",
        original: origById.get(id),
        revised: revById.get(id),
      });
    });

    comparison.activities_rescheduled.forEach((item, idx) => {
      const id = String(item.activity_id || "");
      out.push({
        key: `resc-${id}-${idx}`,
        kind: "rescheduled",
        original: origById.get(id),
        revised: revById.get(id),
        reason: "Time or day adjusted to resolve conflict",
      });
    });

    comparison.activities_replaced.forEach((item, idx) => {
      const oldId = String(item.removed_id || "");
      const newId = String(item.replacement_id || "");
      out.push({
        key: `repl-${oldId}-${newId}-${idx}`,
        kind: "replaced",
        original: origById.get(oldId),
        revised: revById.get(newId),
        reason: item.removed_name
          ? `Replaced ${item.removed_name} with feasible alternative`
          : "Substituted with feasible alternative",
      });
    });

    comparison.activities_removed.forEach((id) => {
      out.push({
        key: `rem-${id}`,
        kind: "removed",
        original: origById.get(id),
        reason: "Removed under updated scenario constraints",
      });
    });

    comparison.activities_added.forEach((id) => {
      out.push({
        key: `add-${id}`,
        kind: "added",
        revised: revById.get(id),
        reason: "Added to fill recovered schedule",
      });
    });

    return out;
  }, [comparison, originalActivities, revisedActivities]);

  const visibleRows = changedOnly ? rows.filter((r) => r.kind !== "preserved") : rows;

  const origDiscretionary =
    comparison.original_budget_minor - comparison.original_expenditure_minor - emergencyReserveMinor;
  const revDiscretionary =
    comparison.revised_budget_minor - comparison.revised_expenditure_minor - emergencyReserveMinor;
  const travelDelta = comparison.revised_travel_duration_min - comparison.original_travel_duration_min;

  return (
    <div className="space-y-5">
      {/* SUMMARY KPI GRID */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-[#64748B]">Activities retained</p>
          <p className="mt-1 font-display text-2xl font-bold text-[#087F8C]">
            {comparison.retention_percentage}%
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">
            {comparison.activities_preserved.length} preserved •{" "}
            {comparison.activities_rescheduled.length} rescheduled
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-[#64748B]">Estimated expenses</p>
          <p className="mt-1 font-display text-xl font-bold text-[#102A43]">
            {formatMinorCurrency(comparison.revised_expenditure_minor, currency)}
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">
            Was {formatMinorCurrency(comparison.original_expenditure_minor, currency)} (
            {comparison.expenditure_difference_minor >= 0 ? "+" : ""}
            {formatMinorCurrency(comparison.expenditure_difference_minor, currency)})
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-[#64748B]">Available to spend</p>
          <p
            className={`mt-1 font-display text-xl font-bold ${
              revDiscretionary < 0 ? "text-[#EF4444]" : "text-[#102A43]"
            }`}
          >
            {formatMinorCurrency(revDiscretionary, currency)}
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">
            Was {formatMinorCurrency(origDiscretionary, currency)} (excl. reserve)
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-medium text-[#64748B]">Est. travel time</p>
          <p className="mt-1 font-display text-xl font-bold text-[#102A43]">
            {comparison.revised_travel_duration_min} min
          </p>
          <p className="mt-0.5 text-[11px] text-[#64748B]">
            Was {comparison.original_travel_duration_min} min ({travelDelta >= 0 ? "+" : ""}
            {travelDelta} min)
          </p>
        </div>
      </div>

      {/* RECONCILIATION PILLS + FILTER */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-[#ECFDF5] px-2.5 py-1 font-semibold text-[#065F46]">
            {KIND_STYLES.preserved.icon} Preserved: {comparison.activities_preserved.length}
          </span>
          <span className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-[#FFFBEB] px-2.5 py-1 font-semibold text-[#92400E]">
            {KIND_STYLES.rescheduled.icon} Rescheduled: {comparison.activities_rescheduled.length}
          </span>
          <span className="inline-flex items-center gap-1 rounded-full border border-purple-200 bg-purple-50 px-2.5 py-1 font-semibold text-purple-800">
            {KIND_STYLES.replaced.icon} Replaced: {comparison.activities_replaced.length}
          </span>
          <span className="inline-flex items-center gap-1 rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 font-semibold text-blue-800">
            {KIND_STYLES.added.icon} Added: {comparison.activities_added.length}
          </span>
          <span className="inline-flex items-center gap-1 rounded-full border border-red-200 bg-[#FEF2F2] px-2.5 py-1 font-semibold text-[#991B1B]">
            {KIND_STYLES.removed.icon} Removed: {comparison.activities_removed.length}
          </span>
          <span className="ml-1 text-[#64748B]">
            ({comparison.original_count} → {comparison.revised_count} activities •{" "}
            {comparison.fixed_bookings_preserved.length} protected bookings intact)
          </span>
        </div>

        <button
          type="button"
          onClick={() => setChangedOnly((c) => !c)}
          aria-pressed={changedOnly}
          className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition-colors ${
            changedOnly
              ? "border-[#087F8C] bg-[#087F8C] text-white"
              : "border-slate-200 bg-[#F8FAF9] text-[#102A43] hover:border-[#087F8C]"
          }`}
        >
          <Filter className="h-3.5 w-3.5" aria-hidden="true" />
          {changedOnly ? "Showing changed only" : "Show changed only"}
        </button>
      </div>

      {/* EXPLANATION SUMMARY */}
      {comparison.explanation.length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-[#F8FAF9] p-4">
          <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#102A43]">
            <Sparkles className="h-3.5 w-3.5 text-[#087F8C]" aria-hidden="true" />
            Why these changes were made
          </p>
          <ul className="mt-2 space-y-1 text-xs text-[#64748B]">
            {comparison.explanation.map((line, i) => (
              <li key={i}>• {line}</li>
            ))}
          </ul>
        </div>
      )}

      {/* SIDE-BY-SIDE COMPARISON ROWS */}
      <div className="space-y-3">
        {visibleRows.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-6 text-center text-sm text-[#64748B]">
            No activity changes under this filter.
          </div>
        ) : (
          visibleRows.map((row) => {
            const style = KIND_STYLES[row.kind];
            const actId = row.revised?.activity_id || row.original?.activity_id || "";
            const isSelected = Boolean(selectedActivityId && actId && selectedActivityId === actId);
            const origCost = row.original?.cost_total_minor ?? 0;
            const revCost = row.revised?.cost_total_minor ?? 0;
            const costDiff = revCost - origCost;

            return (
              <div
                key={row.key}
                onClick={() => actId && onSelectActivity?.(actId)}
                className={`rounded-2xl border p-4 transition-all ${style.borderClass} ${
                  onSelectActivity ? "cursor-pointer hover:border-[#087F8C]" : ""
                } ${isSelected ? "ring-2 ring-[#087F8C]" : ""}`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${style.badgeClass}`}
                  >
                    {style.icon}
                    {style.label}
                  </span>
                  {costDiff !== 0 && (
                    <span className="text-xs font-semibold text-[#102A43]">
                      Cost impact: {costDiff > 0 ? "+" : ""}
                      {formatMinorCurrency(costDiff, currency)}
                    </span>
                  )}
                </div>

                <div className="mt-3 grid gap-3 lg:grid-cols-11 lg:items-center">
                  {/* ORIGINAL */}
                  <div className="rounded-xl border border-slate-200/80 bg-white p-3 lg:col-span-5">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-[#64748B]">
                      Original
                    </p>
                    {row.original ? (
                      <>
                        <p className="mt-1 font-display text-sm font-bold text-[#102A43]">
                          {row.original.name}
                        </p>
                        <p className="mt-0.5 text-xs text-[#64748B]">
                          Day {row.original.day_index + 1} ({addDaysShort(startDate, row.original.day_index)}) •{" "}
                          {formatMinutesToTime(row.original.start_min)} –{" "}
                          {formatMinutesToTime(row.original.end_min)} •{" "}
                          {row.original.cost_total_minor === 0
                            ? "Free"
                            : formatMinorCurrency(row.original.cost_total_minor, currency)}
                        </p>
                      </>
                    ) : (
                      <p className="mt-1 text-xs italic text-[#64748B]">Not in original schedule</p>
                    )}
                  </div>

                  <div className="hidden justify-center lg:col-span-1 lg:flex">
                    <ArrowRight className="h-4 w-4 text-[#64748B]" aria-hidden="true" />
                  </div>

                  {/* PROPOSED */}
                  <div className="rounded-xl border border-slate-200/80 bg-white p-3 lg:col-span-5">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-[#087F8C]">
                      Proposed
                    </p>
                    {row.revised ? (
                      <>
                        <p className="mt-1 font-display text-sm font-bold text-[#102A43]">
                          {row.revised.name}
                        </p>
                        <p className="mt-0.5 text-xs text-[#64748B]">
                          Day {row.revised.day_index + 1} ({addDaysShort(startDate, row.revised.day_index)}) •{" "}
                          {formatMinutesToTime(row.revised.start_min)} –{" "}
                          {formatMinutesToTime(row.revised.end_min)} •{" "}
                          {row.revised.cost_total_minor === 0
                            ? "Free"
                            : formatMinorCurrency(row.revised.cost_total_minor, currency)}
                        </p>
                      </>
                    ) : (
                      <p className="mt-1 text-xs italic text-[#991B1B]">Removed from proposed schedule</p>
                    )}
                  </div>
                </div>

                {row.reason && (
                  <p className="mt-2 text-xs text-[#64748B]">
                    <strong className="text-[#102A43]">Reason:</strong> {row.reason}
                  </p>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* EXPANDABLE TECHNICAL DETAILS */}
      <div className="rounded-2xl border border-slate-200 bg-white">
        <button
          type="button"
          onClick={() => setShowTech((s) => !s)}
          className="flex w-full items-center justify-between px-4 py-3 text-xs font-semibold text-[#102A43]"
        >
          <span className="inline-flex items-center gap-2">
            <Wrench className="h-3.5 w-3.5 text-[#087F8C]" aria-hidden="true" />
            Technical details, solver status & validation
          </span>
          {showTech ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
        </button>

        {showTech && (
          <div className="space-y-2 border-t border-slate-200 px-4 py-3 text-xs text-[#64748B]">
            <div className="flex flex-wrap items-center gap-2">
              {solverStatus && <StatusBadge label={`Solver: ${solverStatus}`} tone="info" />}
              {typeof solverRuntimeMs === "number" && (
                <StatusBadge label={`Runtime: ${Math.round(solverRuntimeMs)} ms`} tone="neutral" />
              )}
              {recoveryStage && <StatusBadge label={`Stage: ${recoveryStage}`} tone="neutral" />}
              <DataProvenanceBadge provenance={provenance} />
            </div>
            {validationSummary && (
              <p className="flex items-center gap-1.5 text-[#102A43]">
                <ShieldCheck className="h-3.5 w-3.5 text-[#10B981]" aria-hidden="true" />
                {validationSummary}
              </p>
            )}
            {validationChecks.length > 0 && (
              <p>Checks run: {validationChecks.join(", ")}</p>
            )}
            <p className="text-[11px]">
              Note: Travel durations use Haversine straight-line road-factor estimates unless explicit route legs are provided.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
