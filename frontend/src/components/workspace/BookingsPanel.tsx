"use client";

import React from "react";
import { Building2, Calendar, Lock, TrainFront } from "lucide-react";
import type { Booking } from "@/lib/types";
import { formatMinorCurrency } from "@/lib/currency";
import { DataProvenanceBadge, StatusBadge } from "@/components/ui/Badges";
import { EmptyState } from "@/components/ui/States";

function formatUtcDateTime(iso: string): string {
  const dt = new Date(iso);
  return dt.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "UTC",
  });
}

export function BookingsPanel({
  transport,
  accommodation,
  isDemo,
}: {
  transport: Booking[];
  accommodation: Booking[];
  isDemo: boolean;
}) {
  const all = [...transport, ...accommodation];

  if (all.length === 0) {
    return (
      <EmptyState
        title="No transportation or stay bookings recorded"
        description="Custom trips start without external reservations. Manual booking entry will be added in a future update."
      />
    );
  }

  return (
    <div className="space-y-6">
      {isDemo && (
        <div className="rounded-2xl border border-[#087F8C]/25 bg-[#E6F4F5]/40 p-4 text-xs text-[#102A43]">
          <strong>Demonstration bookings:</strong> Train schedules, stays, and prices below are illustrative
          curated/estimated records—not live external reservations.
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {/* TRANSPORTATION */}
        <div className="space-y-3">
          <h3 className="flex items-center gap-2 font-display text-base font-bold text-[#102A43]">
            <TrainFront className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
            Transportation ({transport.length})
          </h3>
          {transport.map((b) => (
            <div key={b.id} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <DataProvenanceBadge provenance={b.provenance} />
                <div className="flex items-center gap-1.5">
                  <StatusBadge label={b.status} tone={b.status === "booked" ? "success" : "neutral"} />
                  {b.is_locked && <StatusBadge label="Protected" tone="info" />}
                </div>
              </div>
              <h4 className="mt-2 font-display text-sm font-bold text-[#102A43]">{b.title}</h4>
              <p className="mt-1 text-xs text-[#64748B]">
                {b.origin || "Origin"} to {b.destination || "Destination"}
              </p>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2.5 text-xs">
                <span className="inline-flex items-center gap-1 text-[#64748B]">
                  <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                  {formatUtcDateTime(b.start_at)} – {formatUtcDateTime(b.end_at)} UTC
                </span>
                <span className="font-bold text-[#102A43]">
                  {formatMinorCurrency(b.cost_minor, b.currency)}
                </span>
              </div>
            </div>
          ))}
        </div>

        {/* ACCOMMODATION */}
        <div className="space-y-3">
          <h3 className="flex items-center gap-2 font-display text-base font-bold text-[#102A43]">
            <Building2 className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
            Accommodation ({accommodation.length})
          </h3>
          {accommodation.map((b) => (
            <div key={b.id} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <DataProvenanceBadge provenance={b.provenance} />
                <div className="flex items-center gap-1.5">
                  <StatusBadge label={b.status} tone={b.status === "booked" ? "success" : "neutral"} />
                  <StatusBadge
                    label={b.is_locked ? "Fixed" : "Flexible"}
                    tone={b.is_locked ? "info" : "neutral"}
                  />
                </div>
              </div>
              <h4 className="mt-2 font-display text-sm font-bold text-[#102A43]">{b.title}</h4>
              <p className="mt-1 flex items-center gap-1 text-xs text-[#64748B]">
                <Lock className="h-3 w-3" aria-hidden="true" />
                {b.is_locked ? "Protected check-in/out commitment" : "Flexible stay"}
              </p>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2.5 text-xs">
                <span className="inline-flex items-center gap-1 text-[#64748B]">
                  <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                  {formatUtcDateTime(b.start_at)} – {formatUtcDateTime(b.end_at)} UTC
                </span>
                <span className="font-bold text-[#102A43]">
                  {formatMinorCurrency(b.cost_minor, b.currency)}
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
