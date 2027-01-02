"use client";

import React, { use, useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  CheckCircle2,
  FlaskConical,
  History,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { apiClient, ApiError } from "@/lib/api";
import { formatDateRange, formatMinorCurrency } from "@/lib/currency";
import type {
  DisruptionEventRequest,
  ProposalResponse,
  SimulateResponse,
} from "@/lib/types";
import { useToast } from "@/components/providers/QueryProvider";
import { BrandLogo } from "@/components/ui/BrandLogo";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { StatusBadge } from "@/components/ui/Badges";
import { ConfirmationDialog, ErrorState, LoadingSkeleton } from "@/components/ui/States";
import { ScenarioSelector } from "@/components/disruption/ScenarioSelector";
import { ItineraryComparisonView } from "@/components/disruption/ItineraryComparisonView";
import { ComparisonMapView } from "@/components/disruption/ComparisonMapView";
import { InfeasibilityPanel } from "@/components/disruption/InfeasibilityPanel";

export default function DisruptionCentrePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [simResult, setSimResult] = useState<SimulateResponse | null>(null);
  const [lastEvent, setLastEvent] = useState<DisruptionEventRequest | null>(null);
  const [pendingProposal, setPendingProposal] = useState<ProposalResponse | null>(null);
  const [selectedActivityId, setSelectedActivityId] = useState<string | null>(null);
  const [confirmApproveOpen, setConfirmApproveOpen] = useState(false);

  const simAbortRef = useRef<AbortController | null>(null);
  const simReqSeqRef = useRef(0);

  const {
    data: twin,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["digital-twin", id],
    queryFn: ({ signal }) => apiClient.getDigitalTwin(id, signal),
  });

  const { data: recentSims = [] } = useQuery({
    queryKey: ["simulations", id],
    queryFn: ({ signal }) => apiClient.listSimulations(id, signal),
    enabled: Boolean(twin),
  });

  const simMutation = useMutation({
    mutationFn: async ({
      event,
      timeoutSeconds = 5,
    }: {
      event: DisruptionEventRequest;
      timeoutSeconds?: number;
    }) => {
      simAbortRef.current?.abort();
      const ctrl = new AbortController();
      simAbortRef.current = ctrl;
      const seq = ++simReqSeqRef.current;
      const res = await apiClient.simulateScenario(
        id,
        { event, timeout_seconds: timeoutSeconds },
        ctrl.signal,
      );
      return { res, seq };
    },
    onSuccess: ({ res, seq }) => {
      if (seq !== simReqSeqRef.current) return;
      setSimResult(res);
      setPendingProposal(null);
      setSelectedActivityId(null);
      queryClient.invalidateQueries({ queryKey: ["simulations", id] });
    },
    onError: (err) => {
      if (err instanceof Error && err.name === "AbortError") return;
      pushToast({
        variant: "error",
        title: "Simulation failed",
        description: err instanceof ApiError ? err.message : "Could not run simulation.",
      });
    },
  });

  const recoverMutation = useMutation({
    mutationFn: (event: DisruptionEventRequest) =>
      apiClient.recoverFromDisruption(id, { event, timeout_seconds: 5 }),
    onSuccess: (res) => {
      if (res.proposal) {
        setPendingProposal(res.proposal);
        queryClient.invalidateQueries({ queryKey: ["proposals", id] });
        queryClient.invalidateQueries({ queryKey: ["decisions", id] });
        pushToast({
          variant: "info",
          title: "Recovery proposal ready",
          description: "Review the proposed changes and approve when ready.",
        });
      } else {
        pushToast({
          variant: "error",
          title: "No feasible recovery proposal",
          description:
            res.optimization_result.infeasibility_diagnostics[0] ||
            "Constraints prevented creating a valid recovery proposal.",
        });
      }
    },
    onError: (err) => {
      pushToast({
        variant: "error",
        title: "Could not create proposal",
        description: err instanceof ApiError ? err.message : "Recovery request failed.",
      });
    },
  });

  const approveMutation = useMutation({
    mutationFn: (proposalId: string) => apiClient.approveProposal(id, proposalId),
    onSuccess: (version) => {
      setConfirmApproveOpen(false);
      setPendingProposal((p) => (p ? { ...p, status: "approved" } : null));
      queryClient.invalidateQueries({ queryKey: ["digital-twin", id] });
      queryClient.invalidateQueries({ queryKey: ["trips"] });
      queryClient.invalidateQueries({ queryKey: ["proposals", id] });
      queryClient.invalidateQueries({ queryKey: ["decisions", id] });
      queryClient.invalidateQueries({ queryKey: ["versions", id] });
      queryClient.invalidateQueries({ queryKey: ["simulations", id] });
      pushToast({
        variant: "success",
        title: `Itinerary v${version.version_number} activated`,
        description: "Your updated plan is saved. Previous versions remain in history.",
      });
    },
    onError: (err) => {
      setConfirmApproveOpen(false);
      const isConflict = err instanceof ApiError && err.status === 409;
      pushToast({
        variant: "error",
        title: isConflict ? "Itinerary updated elsewhere" : "Approval failed",
        description: isConflict
          ? "Your itinerary changed since this proposal was created. Run a new simulation to refresh."
          : err instanceof ApiError
          ? err.message
          : "Could not approve proposal.",
      });
    },
  });

  const rejectMutation = useMutation({
    mutationFn: (proposalId: string) => apiClient.rejectProposal(id, proposalId),
    onSuccess: (updated) => {
      setPendingProposal(updated);
      queryClient.invalidateQueries({ queryKey: ["proposals", id] });
      queryClient.invalidateQueries({ queryKey: ["decisions", id] });
      pushToast({
        variant: "info",
        title: "Proposal rejected",
        description: "Your active itinerary remains unchanged.",
      });
    },
    onError: (err) => {
      pushToast({
        variant: "error",
        title: "Rejection failed",
        description: err instanceof ApiError ? err.message : "Could not reject proposal.",
      });
    },
  });

  const handleRunSim = (event: DisruptionEventRequest) => {
    setLastEvent(event);
    simMutation.mutate({ event, timeoutSeconds: 5 });
  };

  const isFeasibleResult =
    simResult && (simResult.solver_status === "OPTIMAL" || simResult.solver_status === "FEASIBLE");

  return (
    <div className="min-h-screen bg-[#F8FAF9]">
      <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur-md">
        <div className="mx-auto flex min-h-16 max-w-[1440px] flex-wrap items-center justify-between gap-2 px-3 py-2 sm:px-6">
          <div className="flex items-center gap-2.5 sm:gap-4">
            <BrandLogo />
            <Link
              href={`/trips/${id}`}
              className="inline-flex items-center gap-1 text-xs font-medium text-[#64748B] hover:text-[#102A43] sm:text-sm"
            >
              <ArrowLeft className="h-3.5 w-3.5 sm:h-4 sm:w-4" aria-hidden="true" />
              <span className="hidden sm:inline">Workspace</span>
            </Link>
          </div>
          <nav aria-label="Disruption Lab navigation" className="flex items-center gap-1.5 sm:gap-2">
            <Link
              href={`/trips/${id}/simulate`}
              className="inline-flex items-center gap-1 rounded-xl bg-[#102A43] px-2.5 py-1.5 text-xs font-semibold text-white sm:px-3"
            >
              <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
              What-if Lab
            </Link>
            <Link
              href={`/trips/${id}/decisions`}
              className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-[#102A43] hover:bg-slate-50 sm:px-3"
            >
              <History className="h-3.5 w-3.5 text-[#087F8C]" aria-hidden="true" />
              <span>Decisions<span className="hidden sm:inline"> &amp; Versions</span></span>
            </Link>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-[1280px] space-y-6 px-4 py-6 sm:px-6">
        {isLoading && <LoadingSkeleton rows={4} />}

        {isError && (
          <ErrorState
            title="Unable to load What-if Lab"
            message={error instanceof ApiError ? error.message : "Could not load trip data."}
            onRetry={() => refetch()}
          />
        )}

        {!isLoading && !isError && twin && (
          <>
            {/* COMPACT TRIP SUMMARY BAR */}
            <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-xs">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h1 className="font-display text-xl font-extrabold text-[#102A43]">
                    What-if Lab — {twin.trip.title}
                  </h1>
                  <StatusBadge
                    label={
                      twin.active_version
                        ? `Itinerary v${twin.active_version.version_number}`
                        : "Itinerary pending"
                    }
                    tone={twin.active_version ? "success" : "warning"}
                  />
                </div>
                <p className="mt-1 text-xs text-[#64748B]">
                  {formatDateRange(twin.trip.start_date, twin.trip.end_date)} •{" "}
                  {twin.trip.num_travellers} travellers •{" "}
                  {twin.scheduled_activities.length} scheduled activities
                </p>
              </div>
              <div className="flex flex-wrap gap-4 text-right text-xs">
                <div>
                  <span className="text-[#64748B]">Total budget</span>
                  <p className="font-display text-base font-bold text-[#102A43]">
                    {formatMinorCurrency(twin.budget_summary.total_budget_minor, twin.trip.currency)}
                  </p>
                </div>
                <div>
                  <span className="text-[#64748B]">Available to spend</span>
                  <p className="font-display text-base font-bold text-[#087F8C]">
                    {formatMinorCurrency(
                      twin.budget_summary.discretionary_remaining_minor,
                      twin.trip.currency,
                    )}
                  </p>
                </div>
              </div>
            </div>

            {/* SCENARIO SELECTOR */}
            <ScenarioSelector
              twin={twin}
              onRunSimulation={handleRunSim}
              isSimulating={simMutation.isPending}
            />

            {/* SIMULATION OUTPUT */}
            {simResult && (
              <section aria-label="Simulation results" className="space-y-6">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#087F8C]/30 bg-[#E6F4F5]/40 px-4 py-3">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-wider text-[#087F8C]">
                      Isolated simulation result
                    </p>
                    <p className="text-sm font-semibold text-[#102A43]">
                      {simResult.impact_report.summary}
                    </p>
                  </div>
                  <StatusBadge label="Active trip unchanged" tone="success" />
                </div>

                {!isFeasibleResult ? (
                  <InfeasibilityPanel
                    solverStatus={simResult.solver_status}
                    diagnostics={simResult.infeasibility_diagnostics}
                    relaxations={simResult.suggested_relaxations}
                    budgetDiagnostics={simResult.budget_diagnostics}
                    currency={twin.trip.currency}
                    onRetryLongerTimeout={
                      lastEvent
                        ? () => simMutation.mutate({ event: lastEvent, timeoutSeconds: 12 })
                        : undefined
                    }
                    isRetrying={simMutation.isPending}
                  />
                ) : (
                  <>
                    <ItineraryComparisonView
                      comparison={simResult.comparison}
                      originalActivities={twin.scheduled_activities}
                      revisedActivities={simResult.scheduled_activities}
                      startDate={twin.trip.start_date}
                      currency={twin.trip.currency}
                      emergencyReserveMinor={twin.budget_summary.protected_emergency_reserve_minor}
                      solverStatus={simResult.solver_status}
                      solverRuntimeMs={simResult.solver_runtime_ms}
                      validationSummary={simResult.validation_report.summary}
                      validationChecks={simResult.validation_report.checks_run}
                      provenance={simResult.provenance}
                      selectedActivityId={selectedActivityId}
                      onSelectActivity={setSelectedActivityId}
                    />

                    <ComparisonMapView
                      originalActivities={twin.scheduled_activities}
                      revisedActivities={simResult.scheduled_activities}
                      comparison={simResult.comparison}
                      selectedActivityId={selectedActivityId}
                      onSelectActivity={setSelectedActivityId}
                    />

                    {/* SAFE TRANSITION TO PROPOSAL & EXPLICIT APPROVAL */}
                    <div className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs sm:p-6">
                      {!pendingProposal ? (
                        <div className="flex flex-wrap items-center justify-between gap-4">
                          <div>
                            <h3 className="font-display text-base font-bold text-[#102A43]">
                              Ready to apply these changes?
                            </h3>
                            <p className="mt-0.5 text-xs text-[#64748B]">
                              Create a validated recovery proposal to review and explicitly approve
                              as a new immutable itinerary version.
                            </p>
                          </div>
                          <PrimaryButton
                            onClick={() => lastEvent && recoverMutation.mutate(lastEvent)}
                            isLoading={recoverMutation.isPending}
                            disabled={!lastEvent}
                          >
                            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                            Review proposed changes
                          </PrimaryButton>
                        </div>
                      ) : (
                        <div className="space-y-4">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <h3 className="font-display text-base font-bold text-[#102A43]">
                                Recovery Proposal
                              </h3>
                              <p className="text-xs text-[#64748B]">{pendingProposal.summary}</p>
                            </div>
                            <StatusBadge
                              label={pendingProposal.status}
                              tone={
                                pendingProposal.status === "approved"
                                  ? "success"
                                  : pendingProposal.status === "rejected" ||
                                    pendingProposal.status === "stale"
                                  ? "danger"
                                  : "warning"
                              }
                            />
                          </div>

                          {pendingProposal.status === "pending" && (
                            <div className="flex flex-wrap items-center gap-3">
                              <PrimaryButton
                                onClick={() => setConfirmApproveOpen(true)}
                                isLoading={approveMutation.isPending}
                                disabled={rejectMutation.isPending}
                              >
                                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                                Approve & apply changes
                              </PrimaryButton>
                              <SecondaryButton
                                onClick={() => rejectMutation.mutate(pendingProposal.id)}
                                isLoading={rejectMutation.isPending}
                                disabled={approveMutation.isPending}
                              >
                                <XCircle className="h-4 w-4" aria-hidden="true" />
                                Reject proposal
                              </SecondaryButton>
                            </div>
                          )}

                          {pendingProposal.status === "approved" && (
                            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-200 bg-[#ECFDF5] p-4 text-xs text-[#065F46]">
                              <span className="font-semibold">
                                Proposal approved and saved as a new active itinerary version.
                              </span>
                              <Link
                                href={`/trips/${id}`}
                                className="font-bold underline hover:text-[#102A43]"
                              >
                                View updated itinerary →
                              </Link>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  </>
                )}
              </section>
            )}

            {/* RECENT SIMULATIONS */}
            {recentSims.length > 0 && (
              <section className="rounded-3xl border border-slate-200 bg-white p-5 shadow-xs">
                <h2 className="font-display text-sm font-bold text-[#102A43]">
                  Recent isolated simulations ({recentSims.length})
                </h2>
                <div className="mt-3 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                  {recentSims.slice(0, 6).map((s) => (
                    <div
                      key={s.id}
                      className="rounded-xl border border-slate-200 bg-[#F8FAF9] p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold capitalize text-[#102A43]">
                          {s.scenario_type.replace(/_/g, " ")}
                        </span>
                        <StatusBadge label="Simulated" tone="info" />
                      </div>
                      <p className="mt-1 text-[#64748B]">
                        Retained {s.comparison_diff.retention_percentage}% •{" "}
                        {formatMinorCurrency(s.comparison_diff.revised_expenditure_minor, twin.trip.currency)}
                      </p>
                    </div>
                  ))}
                </div>
              </section>
            )}
          </>
        )}

        <ConfirmationDialog
          open={confirmApproveOpen}
          title="Approve & apply recovery plan?"
          description="This creates a new immutable itinerary version as your active plan while keeping all previous versions in history."
          confirmLabel="Approve & apply"
          onConfirm={() => pendingProposal && approveMutation.mutate(pendingProposal.id)}
          onCancel={() => setConfirmApproveOpen(false)}
        />
      </main>
    </div>
  );
}
