"use client";

import React from "react";
import { AlertTriangle, Clock, RefreshCw, ShieldAlert } from "lucide-react";
import type { BudgetDiagnostics, OptimizationResult } from "@/lib/types";
import { formatMinorCurrency } from "@/lib/currency";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { StatusBadge } from "@/components/ui/Badges";

export function InfeasibilityPanel({
  solverStatus,
  diagnostics,
  relaxations,
  budgetDiagnostics,
  currency = "INR",
  onAdjustScenario,
  onRetryLongerTimeout,
  isRetrying = false,
}: {
  solverStatus: OptimizationResult["solver_status"];
  diagnostics: string[];
  relaxations: string[];
  budgetDiagnostics?: BudgetDiagnostics | null;
  currency?: string;
  onAdjustScenario?: () => void;
  onRetryLongerTimeout?: () => void;
  isRetrying?: boolean;
}) {
  const isUnknown = solverStatus === "UNKNOWN";

  return (
    <div
      role="alert"
      className={`rounded-3xl border p-6 shadow-xs ${
        isUnknown ? "border-amber-300 bg-[#FFFBEB]" : "border-red-200 bg-[#FEF2F2]"
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          {isUnknown ? (
            <Clock className="mt-0.5 h-6 w-6 shrink-0 text-[#F59E0B]" aria-hidden="true" />
          ) : (
            <ShieldAlert className="mt-0.5 h-6 w-6 shrink-0 text-[#EF4444]" aria-hidden="true" />
          )}
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3
                className={`font-display text-lg font-bold ${
                  isUnknown ? "text-[#92400E]" : "text-[#991B1B]"
                }`}
              >
                {isUnknown
                  ? "No schedule found within the search time limit"
                  : "No feasible itinerary under current constraints"}
              </h3>
              <StatusBadge label={solverStatus} tone={isUnknown ? "warning" : "danger"} />
            </div>
            <p className={`mt-1 text-sm ${isUnknown ? "text-[#92400E]" : "text-[#991B1B]"}`}>
              {isUnknown
                ? "The optimizer could not establish feasibility before timing out. This does not mean the trip is impossible—your active itinerary remains unchanged."
                : "Reroute AI will never fabricate a schedule, cut your protected emergency reserve, or cancel confirmed bookings automatically. Your active itinerary remains unchanged."}
            </p>
          </div>
        </div>
      </div>

      {budgetDiagnostics && (
        <div className="mt-5 rounded-2xl border border-red-200 bg-white p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className="font-display text-sm font-bold text-[#102A43]">
              Financial feasibility breakdown
            </h4>
            <span className="text-[11px] font-medium text-[#64748B]">
              {budgetDiagnostics.is_proven_minimum
                ? "Proven minimum requirement"
                : "Computed lower bound from fixed commitments + reserve"}
            </span>
          </div>

          <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-3">
            <div className="rounded-xl bg-[#F8FAF9] p-3">
              <span className="text-[#64748B]">Requested budget</span>
              <p className="mt-0.5 font-display text-base font-bold text-[#102A43]">
                {formatMinorCurrency(budgetDiagnostics.requested_budget_minor, currency)}
              </p>
            </div>
            <div className="rounded-xl bg-[#F8FAF9] p-3">
              <span className="text-[#64748B]">Current projected expenses</span>
              <p className="mt-0.5 font-display text-base font-bold text-[#102A43]">
                {formatMinorCurrency(budgetDiagnostics.current_projected_expenditure_minor, currency)}
              </p>
              <span className="text-[11px] text-[#991B1B]">
                Projected shortfall:{" "}
                {formatMinorCurrency(budgetDiagnostics.projected_shortfall_minor, currency)}
              </span>
            </div>
            <div className="rounded-xl bg-[#F8FAF9] p-3">
              <span className="text-[#64748B]">Fixed booking commitments</span>
              <p className="mt-0.5 font-display text-base font-bold text-[#102A43]">
                {formatMinorCurrency(budgetDiagnostics.fixed_commitments_minor, currency)}
              </p>
            </div>
            <div className="rounded-xl bg-[#F8FAF9] p-3">
              <span className="text-[#64748B]">Protected emergency reserve</span>
              <p className="mt-0.5 font-display text-base font-bold text-[#065F46]">
                {formatMinorCurrency(budgetDiagnostics.protected_emergency_reserve_minor, currency)}
              </p>
            </div>
            <div className="rounded-xl bg-[#F8FAF9] p-3">
              <span className="text-[#64748B]">Minimum protected funding</span>
              <p className="mt-0.5 font-display text-base font-bold text-[#102A43]">
                {formatMinorCurrency(budgetDiagnostics.minimum_protected_funding_minor, currency)}
              </p>
            </div>
            <div className="rounded-xl border border-red-200 bg-[#FEF2F2] p-3">
              <span className="text-[#991B1B]">Additional funding needed</span>
              <p className="mt-0.5 font-display text-base font-bold text-[#991B1B]">
                {formatMinorCurrency(budgetDiagnostics.minimum_funding_shortfall_minor, currency)}
              </p>
            </div>
          </div>
        </div>
      )}

      {diagnostics.length > 0 && (
        <div className="mt-4 rounded-2xl border border-slate-200 bg-white p-4">
          <p className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#102A43]">
            <AlertTriangle className="h-3.5 w-3.5 text-[#EF4444]" aria-hidden="true" />
            Blocking constraints
          </p>
          <ul className="mt-2 space-y-1 text-xs text-[#64748B]">
            {diagnostics.map((d, idx) => (
              <li key={idx}>• {d}</li>
            ))}
          </ul>
        </div>
      )}

      {relaxations.length > 0 && (
        <div className="mt-3 rounded-2xl border border-slate-200 bg-white p-4">
          <p className="text-xs font-bold uppercase tracking-wider text-[#102A43]">
            Possible adjustments
          </p>
          <ul className="mt-2 space-y-1 text-xs text-[#64748B]">
            {relaxations.map((r, idx) => (
              <li key={idx}>• {r}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-5 flex flex-wrap gap-3">
        {isUnknown && onRetryLongerTimeout && (
          <PrimaryButton onClick={onRetryLongerTimeout} isLoading={isRetrying}>
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Retry with 12s timeout
          </PrimaryButton>
        )}
        {onAdjustScenario && (
          <SecondaryButton onClick={onAdjustScenario}>Adjust scenario parameters</SecondaryButton>
        )}
      </div>
    </div>
  );
}
