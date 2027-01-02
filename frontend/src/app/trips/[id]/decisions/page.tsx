"use client";

import React, { use, useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  Bot,
  FlaskConical,
  GitCompare,
  History,
  Layers,
} from "lucide-react";
import { apiClient, ApiError } from "@/lib/api";
import { formatMinorCurrency } from "@/lib/currency";
import type { ItineraryComparisonDiff, ItineraryVersion } from "@/lib/types";
import { BrandLogo } from "@/components/ui/BrandLogo";
import { StatusBadge } from "@/components/ui/Badges";
import { ErrorState, LoadingSkeleton } from "@/components/ui/States";
import { ItineraryComparisonView } from "@/components/disruption/ItineraryComparisonView";

type FilterKind = "all" | "ai" | "simulations" | "approved" | "rejected";

interface TimelineEvent {
  id: string;
  timestamp: string;
  category: "ai" | "simulation" | "approved" | "rejected" | "version";
  badgeLabel: string;
  badgeTone: "success" | "warning" | "danger" | "info" | "neutral";
  title: string;
  trigger: string;
  affectedCount: number;
  costDeltaMinor: number;
  versionRef?: string | null;
  validationLabel?: string | null;
  tools?: string[];
  explanation?: string[];
}

function buildVersionDiff(
  base: ItineraryVersion,
  target: ItineraryVersion,
  budgetMinor: number,
): ItineraryComparisonDiff {
  const baseMap = new Map(base.scheduled_activities.map((a) => [a.activity_id || a.name, a]));
  const targetMap = new Map(target.scheduled_activities.map((a) => [a.activity_id || a.name, a]));

  const preserved: string[] = [];
  const rescheduled: ItineraryComparisonDiff["activities_rescheduled"] = [];
  const removed: string[] = [];
  const added: string[] = [];

  baseMap.forEach((orig, key) => {
    const next = targetMap.get(key);
    if (!next) {
      removed.push(key);
    } else if (orig.day_index === next.day_index && orig.start_min === next.start_min) {
      preserved.push(key);
    } else {
      rescheduled.push({
        activity_id: key,
        name: next.name,
        from_day: orig.day_index,
        to_day: next.day_index,
        from_start_min: orig.start_min,
        to_start_min: next.start_min,
      });
    }
  });

  targetMap.forEach((_next, key) => {
    if (!baseMap.has(key)) {
      added.push(key);
    }
  });

  const origExp = base.scheduled_activities.reduce((s, a) => s + a.cost_total_minor, 0);
  const revExp = target.scheduled_activities.reduce((s, a) => s + a.cost_total_minor, 0);
  const origTravel = base.scheduled_activities.reduce((s, a) => s + a.travel_time_from_prev_min, 0);
  const revTravel = target.scheduled_activities.reduce((s, a) => s + a.travel_time_from_prev_min, 0);
  const origCount = base.scheduled_activities.length;
  const retention = origCount > 0 ? Math.round(((preserved.length + rescheduled.length) / origCount) * 1000) / 10 : 100;

  return {
    original_count: origCount,
    revised_count: target.scheduled_activities.length,
    activities_preserved: preserved,
    activities_rescheduled: rescheduled,
    activities_removed: removed,
    activities_added: added,
    activities_replaced: [],
    original_budget_minor: budgetMinor,
    revised_budget_minor: budgetMinor,
    original_expenditure_minor: origExp,
    revised_expenditure_minor: revExp,
    expenditure_difference_minor: revExp - origExp,
    original_travel_duration_min: origTravel,
    revised_travel_duration_min: revTravel,
    fixed_bookings_preserved: [],
    retention_percentage: retention,
    explanation: [
      `Comparing Itinerary v${base.version_number} (${base.creation_reason}) against Itinerary v${target.version_number} (${target.creation_reason}).`,
    ],
  };
}

export default function DecisionsAndVersionsPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  const [section, setSection] = useState<"decisions" | "versions">("decisions");
  const [filter, setFilter] = useState<FilterKind>("all");
  const [baseVersionId, setBaseVersionId] = useState<string>("");
  const [compareVersionId, setCompareVersionId] = useState<string>("");

  const { data: twin, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["digital-twin", id],
    queryFn: ({ signal }) => apiClient.getDigitalTwin(id, signal),
  });

  const { data: decisions = [] } = useQuery({
    queryKey: ["decisions", id],
    queryFn: ({ signal }) => apiClient.listDecisions(id, signal),
    enabled: Boolean(twin),
  });

  const { data: proposals = [] } = useQuery({
    queryKey: ["proposals", id],
    queryFn: ({ signal }) => apiClient.listProposals(id, signal),
    enabled: Boolean(twin),
  });

  const { data: simulations = [] } = useQuery({
    queryKey: ["simulations", id],
    queryFn: ({ signal }) => apiClient.listSimulations(id, signal),
    enabled: Boolean(twin),
  });

  const { data: versions = [] } = useQuery({
    queryKey: ["versions", id],
    queryFn: ({ signal }) => apiClient.listVersions(id, signal),
    enabled: Boolean(twin),
  });

  const timelineEvents = useMemo<TimelineEvent[]>(() => {
    const events: TimelineEvent[] = [];

    decisions.forEach((d) => {
      const isAi = d.tools_executed.length > 0 || d.trigger.toLowerCase().includes("chat");
      events.push({
        id: `dec-${d.id}`,
        timestamp: d.created_at,
        category: d.approval_status === "approved" ? "approved" : d.approval_status === "rejected" ? "rejected" : "ai",
        badgeLabel: isAi ? "AI action" : `Decision (${d.approval_status})`,
        badgeTone:
          d.approval_status === "approved"
            ? "success"
            : d.approval_status === "rejected"
            ? "danger"
            : "info",
        title: d.trigger,
        trigger: d.proposal_id ? `Proposal ${d.proposal_id.slice(0, 8)}` : "Recorded decision",
        affectedCount: d.affected_activities.length,
        costDeltaMinor: d.cost_delta_minor,
        versionRef: d.version_id,
        tools: d.tools_executed,
      });
    });

    proposals.forEach((p) => {
      if (p.status === "approved" || p.status === "rejected") {
        events.push({
          id: `prop-${p.id}`,
          timestamp: p.created_at,
          category: p.status === "approved" ? "approved" : "rejected",
          badgeLabel: p.status === "approved" ? "Approved proposal" : "Rejected proposal",
          badgeTone: p.status === "approved" ? "success" : "danger",
          title: p.summary,
          trigger: p.trigger_type.replace(/_/g, " "),
          affectedCount: p.proposed_activities.length,
          costDeltaMinor: p.comparison?.expenditure_difference_minor ?? 0,
          validationLabel: p.validation_report?.summary,
          explanation: p.comparison?.explanation,
        });
      }
    });

    simulations.forEach((s) => {
      events.push({
        id: `sim-${s.id}`,
        timestamp: s.created_at,
        category: "simulation",
        badgeLabel: "Simulation (isolated)",
        badgeTone: "neutral",
        title: `What-if: ${s.scenario_type.replace(/_/g, " ")}`,
        trigger: String(s.parameters.description || s.scenario_type),
        affectedCount:
          s.comparison_diff.activities_rescheduled.length +
          s.comparison_diff.activities_replaced.length +
          s.comparison_diff.activities_removed.length,
        costDeltaMinor: s.comparison_diff.expenditure_difference_minor,
        explanation: s.comparison_diff.explanation,
      });
    });

    versions.forEach((v) => {
      events.push({
        id: `ver-${v.id}`,
        timestamp: v.created_at,
        category: "version",
        badgeLabel: v.is_active ? `Active v${v.version_number}` : `Version v${v.version_number}`,
        badgeTone: v.is_active ? "success" : "info",
        title: `Itinerary v${v.version_number} saved`,
        trigger: v.creation_reason,
        affectedCount: v.scheduled_activities.length,
        costDeltaMinor: 0,
        versionRef: v.id,
        validationLabel: v.validation_status,
      });
    });

    return events.sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime());
  }, [decisions, proposals, simulations, versions]);

  const filteredEvents = useMemo(() => {
    if (filter === "all") return timelineEvents;
    if (filter === "ai") return timelineEvents.filter((e) => e.category === "ai");
    if (filter === "simulations") return timelineEvents.filter((e) => e.category === "simulation");
    if (filter === "approved")
      return timelineEvents.filter((e) => e.category === "approved" || e.category === "version");
    if (filter === "rejected") return timelineEvents.filter((e) => e.category === "rejected");
    return timelineEvents;
  }, [timelineEvents, filter]);

  const sortedVersions = useMemo(
    () => [...versions].sort((a, b) => b.version_number - a.version_number),
    [versions],
  );

  const selectedBase =
    sortedVersions.find((v) => v.id === baseVersionId) ||
    sortedVersions[sortedVersions.length - 1] ||
    null;
  const selectedCompare =
    sortedVersions.find((v) => v.id === compareVersionId) || sortedVersions[0] || null;

  const versionDiff = useMemo(() => {
    if (!selectedBase || !selectedCompare || !twin) return null;
    return buildVersionDiff(selectedBase, selectedCompare, twin.trip.total_budget_minor);
  }, [selectedBase, selectedCompare, twin]);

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
          <nav aria-label="Decision and simulation navigation" className="flex items-center gap-1.5 sm:gap-2">
            <Link
              href={`/trips/${id}/simulate`}
              className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-[#102A43] hover:bg-slate-50 sm:px-3"
            >
              <FlaskConical className="h-3.5 w-3.5 text-[#087F8C]" aria-hidden="true" />
              What-if Lab
            </Link>
            <Link
              href={`/trips/${id}/decisions`}
              className="inline-flex items-center gap-1 rounded-xl bg-[#102A43] px-2.5 py-1.5 text-xs font-semibold text-white sm:px-3"
            >
              <History className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Decisions<span className="hidden sm:inline"> &amp; Versions</span></span>
            </Link>
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-[1200px] space-y-6 px-4 py-6 sm:px-6">
        {isLoading && <LoadingSkeleton rows={4} />}

        {isError && (
          <ErrorState
            title="Unable to load decision history"
            message={error instanceof ApiError ? error.message : "Could not load trip records."}
            onRetry={() => refetch()}
          />
        )}

        {!isLoading && !isError && twin && (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-xs">
              <div>
                <h1 className="font-display text-xl font-extrabold text-[#102A43]">
                  Decision & Version History — {twin.trip.title}
                </h1>
                <p className="mt-0.5 text-xs text-[#64748B]">
                  Every AI check, isolated simulation, and approved itinerary version is recorded with full provenance.
                </p>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setSection("decisions")}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold ${
                    section === "decisions"
                      ? "bg-[#102A43] text-white"
                      : "border border-slate-200 bg-white text-[#64748B]"
                  }`}
                >
                  <History className="h-3.5 w-3.5" />
                  Decision Timeline ({timelineEvents.length})
                </button>
                <button
                  type="button"
                  onClick={() => setSection("versions")}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold ${
                    section === "versions"
                      ? "bg-[#087F8C] text-white"
                      : "border border-slate-200 bg-white text-[#64748B]"
                  }`}
                >
                  <GitCompare className="h-3.5 w-3.5" />
                  Version History ({sortedVersions.length})
                </button>
              </div>
            </div>

            {section === "decisions" && (
              <div className="space-y-4">
                <div className="flex flex-wrap gap-2">
                  {(
                    [
                      { id: "all", label: "All" },
                      { id: "ai", label: "AI actions" },
                      { id: "simulations", label: "Simulations" },
                      { id: "approved", label: "Approved changes" },
                      { id: "rejected", label: "Rejected proposals" },
                    ] as const
                  ).map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setFilter(f.id)}
                      className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold ${
                        filter === f.id
                          ? "border-[#087F8C] bg-[#087F8C] text-white"
                          : "border-slate-200 bg-white text-[#64748B] hover:text-[#102A43]"
                      }`}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>

                {filteredEvents.length === 0 ? (
                  <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-[#64748B]">
                    No events match this filter yet.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {filteredEvents.map((ev) => (
                      <div
                        key={ev.id}
                        className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <StatusBadge label={ev.badgeLabel} tone={ev.badgeTone} />
                            {ev.validationLabel && (
                              <StatusBadge label={`Validation: ${ev.validationLabel}`} tone="neutral" />
                            )}
                          </div>
                          <span className="text-xs text-[#64748B]">
                            {new Date(ev.timestamp).toLocaleString("en-IN")}
                          </span>
                        </div>
                        <h3 className="mt-2 font-display text-sm font-bold text-[#102A43]">
                          {ev.title}
                        </h3>
                        <p className="mt-0.5 text-xs text-[#64748B]">{ev.trigger}</p>
                        <div className="mt-2 flex flex-wrap items-center gap-4 text-xs text-[#64748B]">
                          <span>Affected items: {ev.affectedCount}</span>
                          {ev.costDeltaMinor !== 0 && (
                            <span>
                              Cost delta: {ev.costDeltaMinor > 0 ? "+" : ""}
                              {formatMinorCurrency(ev.costDeltaMinor, twin.trip.currency)}
                            </span>
                          )}
                          {ev.tools && ev.tools.length > 0 && (
                            <span className="inline-flex items-center gap-1 text-[#087F8C]">
                              <Bot className="h-3.5 w-3.5" />
                              Tools: {ev.tools.join(", ")}
                            </span>
                          )}
                        </div>
                        {ev.explanation && ev.explanation.length > 0 && (
                          <ul className="mt-2 space-y-0.5 border-t border-slate-100 pt-2 text-xs text-[#64748B]">
                            {ev.explanation.map((line, i) => (
                              <li key={i}>• {line}</li>
                            ))}
                          </ul>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {section === "versions" && (
              <div className="space-y-6">
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {sortedVersions.map((v) => (
                    <div
                      key={v.id}
                      className={`rounded-2xl border p-4 ${
                        v.is_active
                          ? "border-emerald-300 bg-[#ECFDF5]/40"
                          : "border-slate-200 bg-white"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="inline-flex items-center gap-1.5 font-display text-sm font-bold text-[#102A43]">
                          <Layers className="h-4 w-4 text-[#087F8C]" />
                          Itinerary v{v.version_number}
                        </span>
                        <StatusBadge
                          label={v.is_active ? "Active" : "Historical (immutable)"}
                          tone={v.is_active ? "success" : "neutral"}
                        />
                      </div>
                      <p className="mt-1 text-xs text-[#64748B]">{v.creation_reason}</p>
                      <p className="mt-2 text-xs text-[#102A43]">
                        {v.scheduled_activities.length} activities •{" "}
                        {new Date(v.created_at).toLocaleString("en-IN")}
                      </p>
                    </div>
                  ))}
                </div>

                {sortedVersions.length >= 2 && selectedBase && selectedCompare && versionDiff && (
                  <div className="space-y-4 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <h2 className="font-display text-base font-bold text-[#102A43]">
                        Compare immutable versions
                      </h2>
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <select
                          aria-label="Base version"
                          value={selectedBase.id}
                          onChange={(e) => setBaseVersionId(e.target.value)}
                          className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 font-semibold text-[#102A43]"
                        >
                          {sortedVersions.map((v) => (
                            <option key={v.id} value={v.id}>
                              v{v.version_number} ({v.creation_reason})
                            </option>
                          ))}
                        </select>
                        <span className="text-[#64748B]">vs</span>
                        <select
                          aria-label="Target version"
                          value={selectedCompare.id}
                          onChange={(e) => setCompareVersionId(e.target.value)}
                          className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 font-semibold text-[#102A43]"
                        >
                          {sortedVersions.map((v) => (
                            <option key={v.id} value={v.id}>
                              v{v.version_number} ({v.creation_reason})
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>

                    <ItineraryComparisonView
                      comparison={versionDiff}
                      originalActivities={selectedBase.scheduled_activities}
                      revisedActivities={selectedCompare.scheduled_activities}
                      startDate={twin.trip.start_date}
                      currency={twin.trip.currency}
                      emergencyReserveMinor={twin.budget_summary.protected_emergency_reserve_minor}
                      validationSummary={`Base: ${selectedBase.validation_status} • Target: ${selectedCompare.validation_status}`}
                      provenance="curated"
                    />
                  </div>
                )}
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
