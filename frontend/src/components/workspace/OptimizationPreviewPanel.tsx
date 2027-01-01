"use client";

import React, { useState } from "react";
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp, RefreshCw, Sparkles, X } from "lucide-react";
import type { OptimizationResult, ScheduledActivity } from "@/lib/types";
import { formatMinorCurrency } from "@/lib/currency";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { StatusBadge } from "@/components/ui/Badges";
import { ItineraryTimeline } from "./ItineraryTimeline";

export function OptimizationPreviewPanel({
  result,
  startDate,
  durationDays,
  currency,
  selectedDay,
  onSelectDay,
  selectedActivityKey,
  onSelectActivity,
  onUseItinerary,
  onRegenerate,
  onDiscard,
  isActivating,
  isRegenerating,
}: {
  result: OptimizationResult;
  startDate: string;
  durationDays: number;
  currency: string;
  selectedDay: number | "all";
  onSelectDay: (day: number | "all") => void;
  selectedActivityKey: string | null;
  onSelectActivity: (act: ScheduledActivity, key: string) => void;
  onUseItinerary: (proposalId: string) => void;
  onRegenerate: () => void;
  onDiscard: () => void;
  isActivating: boolean;
  isRegenerating: boolean;
}) {
  const [showTech, setShowTech] = useState(false);

  const isSuccess =
    (result.solver_status === "OPTIMAL" || result.solver_status === "FEASIBLE") &&
    result.validation_report.is_valid;

  const statusLabel =
    result.solver_status === "OPTIMAL" || result.solver_status === "FEASIBLE"
      ? "Schedule ready"
      : result.solver_status === "UNKNOWN"
      ? "Time limit reached"
      : "No feasible schedule found";

  const statusTone = isSuccess
    ? "success"
    : result.solver_status === "UNKNOWN"
    ? "warning"
    : "danger";

  return (
    <div className="space-y-5 rounded-3xl border-2 border-[#087F8C]/35 bg-white p-5 shadow-sm sm:p-6">
      <div className="flex flex-col justify-between gap-4 border-b border-slate-100 pb-4 sm:flex-row sm:items-center">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 font-display text-sm font-bold text-[#087F8C]">
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              Your suggested itinerary
            </span>
            <StatusBadge label={statusLabel} tone={statusTone} />
            <StatusBadge label="Preview — Not yet saved" tone="warning" />
          </div>
          <p className="mt-1 text-sm text-[#64748B]">
            {isSuccess
              ? `${result.scheduled_activities.length} activities • Estimated activity cost ${formatMinorCurrency(
                  result.estimated_activity_cost_minor,
                  currency,
                )} • ~${result.total_travel_time_min} min est. travel`
              : result.solver_status === "UNKNOWN"
              ? "The planner reached its time limit before finding a complete schedule. This does not mean your trip is impossible—try regenerating or adjusting your pace."
              : "Could not fit a valid schedule inside your current constraints."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {isSuccess && result.proposal_id && (
            <PrimaryButton
              onClick={() => onUseItinerary(result.proposal_id!)}
              isLoading={isActivating}
              disabled={isRegenerating}
            >
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              Use this itinerary
            </PrimaryButton>
          )}
          <SecondaryButton
            onClick={onRegenerate}
            isLoading={isRegenerating}
            disabled={isActivating}
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Regenerate
          </SecondaryButton>
          <SecondaryButton onClick={onDiscard} disabled={isActivating || isRegenerating}>
            <X className="h-4 w-4" aria-hidden="true" />
            Discard preview
          </SecondaryButton>
        </div>
      </div>

      {/* INFEASIBLE OR UNKNOWN DIAGNOSTICS */}
      {!isSuccess && (
        <div className="rounded-2xl border border-amber-200 bg-[#FFFBEB] p-4 text-sm text-[#92400E]">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div className="space-y-2">
              <p className="font-semibold">Why a schedule could not be finalized</p>
              {result.infeasibility_diagnostics.length > 0 && (
                <ul className="list-disc pl-5 text-xs">
                  {result.infeasibility_diagnostics.map((d, i) => (
                    <li key={i}>{d}</li>
                  ))}
                </ul>
              )}
              {result.suggested_relaxations.length > 0 && (
                <div>
                  <p className="text-xs font-semibold">Suggested adjustments:</p>
                  <ul className="list-disc pl-5 text-xs">
                    {result.suggested_relaxations.map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* EXPANDABLE TECHNICAL DETAILS */}
      <div>
        <button
          type="button"
          onClick={() => setShowTech((s) => !s)}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#64748B] hover:text-[#102A43]"
        >
          {showTech ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          Technical details & validation
        </button>
        {showTech && (
          <div className="mt-2 grid gap-2 rounded-xl bg-slate-50 p-3 text-xs text-[#64748B] sm:grid-cols-3">
            <div>
              <span className="font-semibold text-[#102A43]">Solver status:</span> {result.solver_status}
            </div>
            <div>
              <span className="font-semibold text-[#102A43]">Solve time:</span> {result.solver_runtime_ms} ms
            </div>
            <div>
              <span className="font-semibold text-[#102A43]">Validation:</span> {result.validation_report.summary}
            </div>
          </div>
        )}
      </div>

      {/* FULL SUGGESTED ACTIVITIES BY DAY */}
      {isSuccess && (
        <ItineraryTimeline
          startDate={startDate}
          durationDays={durationDays}
          activities={result.scheduled_activities}
          currency={currency}
          selectedDay={selectedDay}
          onSelectDay={onSelectDay}
          selectedActivityKey={selectedActivityKey}
          onSelectActivity={onSelectActivity}
          isPreview
        />
      )}
    </div>
  );
}
