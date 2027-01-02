"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowRightLeft, Clock, MapPin, ShieldAlert, X } from "lucide-react";
import { apiClient } from "@/lib/api";
import { formatMinorCurrency } from "@/lib/currency";
import { DataProvenanceBadge, StatusBadge } from "@/components/ui/Badges";
import { EmptyState, LoadingSkeleton } from "@/components/ui/States";

export function BackupAlternativesDrawer({
  tripId,
  open,
  onClose,
}: {
  tripId: string;
  open: boolean;
  onClose: () => void;
}) {
  const { data: groups = [], isLoading } = useQuery({
    queryKey: ["trip-backups", tripId],
    queryFn: ({ signal }) => apiClient.getTripBackups(tripId, undefined, signal),
    enabled: open,
  });

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="Backup activity alternatives"
    >
      <div className="flex h-full w-full max-w-lg flex-col bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-2">
            <ArrowRightLeft className="h-5 w-5 text-[#087F8C]" aria-hidden="true" />
            <div>
              <h2 className="font-display text-lg font-bold text-[#102A43]">Backup alternatives</h2>
              <p className="text-xs text-[#64748B]">
                Compatible fallback options for your scheduled activities
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close backup alternatives"
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="border-b border-amber-200 bg-amber-50 px-5 py-2.5 text-xs text-amber-900">
          <span className="inline-flex items-center gap-1.5 font-medium">
            <ShieldAlert className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            Suggestions only: alternatives are not automatically applied. Use What-if Lab or the AI Assistant to validate schedule &amp; budget impact.
          </span>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          {isLoading ? (
            <LoadingSkeleton rows={3} />
          ) : groups.length === 0 ? (
            <EmptyState
              title="No backup recommendations yet"
              description="Generate or activate an itinerary first so Reroute AI can match nearby backup options for each scheduled stop."
            />
          ) : (
            groups.map((g, idx) => (
              <div
                key={`${g.scheduled_activity_id || g.scheduled_activity_name}-${idx}`}
                className="rounded-2xl border border-slate-200 bg-[#F8FAF9] p-4"
              >
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-display text-sm font-bold text-[#102A43]">
                    Day {g.day_index + 1}: {g.scheduled_activity_name}
                  </h3>
                  <StatusBadge label={`${g.alternatives.length} options`} tone="neutral" />
                </div>

                {g.alternatives.length === 0 ? (
                  <p className="mt-2 text-xs text-[#64748B]">
                    No unscheduled backup candidates found within current budget &amp; distance filters.
                  </p>
                ) : (
                  <div className="mt-3 space-y-2.5">
                    {g.alternatives.map((alt) => (
                      <div
                        key={alt.activity_id}
                        className="rounded-xl border border-slate-200 bg-white p-3"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-sm text-[#102A43]">{alt.name}</span>
                          <DataProvenanceBadge provenance={alt.provenance as "curated" | "estimated"} />
                        </div>
                        <div className="mt-1.5 flex flex-wrap items-center gap-3 text-xs text-[#64748B]">
                          <span className="inline-flex items-center gap-1">
                            <Clock className="h-3 w-3" aria-hidden="true" />
                            {alt.duration_min} min
                          </span>
                          {alt.distance_km !== null && alt.distance_km !== undefined && (
                            <span className="inline-flex items-center gap-1">
                              <MapPin className="h-3 w-3" aria-hidden="true" />
                              {alt.distance_km} km away
                            </span>
                          )}
                          <span className="font-semibold text-[#102A43]">
                            {alt.cost_total_minor === 0
                              ? "Free"
                              : formatMinorCurrency(alt.cost_total_minor, alt.currency)}
                          </span>
                          <StatusBadge
                            label={alt.is_outdoor ? "Outdoor" : "Indoor"}
                            tone={alt.is_outdoor ? "neutral" : "success"}
                          />
                        </div>
                        {alt.reasons.length > 0 && (
                          <p className="mt-1.5 text-[11px] text-[#087F8C]">
                            {alt.reasons.join(" • ")}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
