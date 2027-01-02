"use client";

import React, { useState } from "react";
import {
  Calendar,
  Car,
  ChevronDown,
  ChevronUp,
  Clock,
  CloudRain,
  Compass,
  Landmark,
  Lock,
  MapPin,
  Mountain,
  Palmtree,
  Sun,
  Trees,
} from "lucide-react";
import type { Booking, ScheduledActivity } from "@/lib/types";
import { formatMinorCurrency, formatMinutesToTime } from "@/lib/currency";
import { DataProvenanceBadge, StatusBadge } from "@/components/ui/Badges";

function addDaysIso(startDateStr: string, dayOffset: number): string {
  const dt = new Date(`${startDateStr}T00:00:00Z`);
  dt.setUTCDate(dt.getUTCDate() + dayOffset);
  return dt.toISOString().slice(0, 10);
}

function addDaysFormatted(startDateStr: string, dayOffset: number): string {
  const dt = new Date(`${startDateStr}T00:00:00Z`);
  dt.setUTCDate(dt.getUTCDate() + dayOffset);
  return dt.toLocaleDateString("en-US", {
    weekday: "short",
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

function getCategoryIcon(category: string) {
  const c = category.toLowerCase();
  if (c.includes("nature")) return <Trees className="h-4 w-4 text-[#10B981]" aria-hidden="true" />;
  if (c.includes("beach")) return <Palmtree className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />;
  if (c.includes("adventure")) return <Mountain className="h-4 w-4 text-[#F59E0B]" aria-hidden="true" />;
  if (c.includes("culture") || c.includes("history"))
    return <Landmark className="h-4 w-4 text-[#102A43]" aria-hidden="true" />;
  return <Compass className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />;
}

export function ItineraryTimeline({
  startDate,
  durationDays,
  activities,
  currency,
  selectedDay,
  onSelectDay,
  selectedActivityKey,
  onSelectActivity,
  transportationBookings = [],
  isPreview = false,
}: {
  startDate: string;
  durationDays: number;
  activities: ScheduledActivity[];
  currency: string;
  selectedDay: number | "all";
  onSelectDay: (day: number | "all") => void;
  selectedActivityKey: string | null;
  onSelectActivity: (act: ScheduledActivity, key: string) => void;
  transportationBookings?: Booking[];
  isPreview?: boolean;
}) {
  const [expandedKey, setExpandedKey] = useState<string | null>(null);

  const dayNumbers = Array.from({ length: Math.max(1, durationDays) }, (_, i) => i);
  const visibleDays = selectedDay === "all" ? dayNumbers : [selectedDay];

  return (
    <div className="space-y-5">
      {/* DAY SELECTOR */}
      <div
        role="tablist"
        aria-label="Filter itinerary by day"
        className="flex flex-wrap gap-2"
      >
        <button
          type="button"
          role="tab"
          aria-selected={selectedDay === "all"}
          onClick={() => onSelectDay("all")}
          className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition-colors ${
            selectedDay === "all"
              ? "bg-[#102A43] text-white"
              : "border border-slate-200 bg-white text-[#64748B] hover:text-[#102A43]"
          }`}
        >
          All days ({activities.length})
        </button>
        {dayNumbers.map((d) => {
          const count = activities.filter((a) => a.day_index === d).length;
          return (
            <button
              key={d}
              type="button"
              role="tab"
              aria-selected={selectedDay === d}
              onClick={() => onSelectDay(d)}
              className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition-colors ${
                selectedDay === d
                  ? "bg-[#087F8C] text-white"
                  : "border border-slate-200 bg-white text-[#64748B] hover:text-[#102A43]"
              }`}
            >
              Day {d + 1} ({count})
            </button>
          );
        })}
      </div>

      {/* TIMELINE DAYS */}
      <div className="space-y-6">
        {visibleDays.map((dayIdx) => {
          const dayIso = addDaysIso(startDate, dayIdx);
          const dayActs = activities
            .filter((a) => a.day_index === dayIdx)
            .sort((a, b) => a.start_min - b.start_min);
          const dayTransport = transportationBookings.filter(
            (b) => b.start_at.slice(0, 10) === dayIso || b.end_at.slice(0, 10) === dayIso,
          );
          const dayCost = dayActs.reduce((sum, a) => sum + a.cost_total_minor, 0);
          const dayTravel = dayActs.reduce((sum, a) => sum + a.travel_time_from_prev_min, 0);

          return (
            <div
              key={dayIdx}
              className={`rounded-2xl border p-4 sm:p-5 ${
                isPreview
                  ? "border-[#087F8C]/30 bg-[#E6F4F5]/20"
                  : "border-slate-200 bg-[#F8FAF9]"
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/80 pb-3">
                <div className="flex items-center gap-2">
                  <Calendar className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
                  <h3 className="font-display text-base font-bold text-[#102A43]">
                    Day {dayIdx + 1} — {addDaysFormatted(startDate, dayIdx)}
                  </h3>
                </div>
                <div className="flex flex-wrap items-center gap-3 text-xs text-[#64748B]">
                  <span>{dayActs.length} activities</span>
                  <span>•</span>
                  <span>
                    {dayCost === 0 ? "Free activities" : formatMinorCurrency(dayCost, currency)}
                  </span>
                  {dayTravel > 0 && (
                    <>
                      <span>•</span>
                      <span>~{dayTravel} min est. travel</span>
                    </>
                  )}
                </div>
              </div>

              {dayActs.length === 0 ? (
                dayTransport.length > 0 ? (
                  <div className="mt-4 space-y-2.5">
                    {dayTransport.map((t) => (
                      <div
                        key={t.id}
                        className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white p-4"
                      >
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <StatusBadge
                              label={dayIdx === durationDays - 1 ? "Departure day" : "Travel leg"}
                              tone="info"
                            />
                            {t.is_locked && <StatusBadge label="Fixed" tone="neutral" />}
                            <DataProvenanceBadge provenance={t.provenance} />
                          </div>
                          <p className="font-display text-sm font-bold text-[#102A43]">{t.title}</p>
                          <p className="text-xs text-[#64748B]">
                            {t.origin && t.destination ? `${t.origin} → ${t.destination} • ` : ""}
                            {new Date(t.start_at).toLocaleTimeString("en-IN", {
                              hour: "2-digit",
                              minute: "2-digit",
                              timeZone: "UTC",
                            })}{" "}
                            –{" "}
                            {new Date(t.end_at).toLocaleTimeString("en-IN", {
                              hour: "2-digit",
                              minute: "2-digit",
                              timeZone: "UTC",
                            })}{" "}
                            UTC
                          </p>
                        </div>
                        <div className="text-right text-sm font-bold text-[#102A43]">
                          {formatMinorCurrency(t.cost_minor, t.currency)}
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="mt-4 rounded-xl border border-dashed border-slate-300 bg-white p-5 text-center text-sm text-[#64748B]">
                    Open day — no scheduled activities yet. Ideal for rest, transit, or flexible exploration.
                  </div>
                )
              ) : (
                <ol className="relative mt-4 space-y-3 border-l-2 border-[#087F8C]/25 pl-4 sm:pl-5">
                  {dayActs.map((act, idx) => {
                    const key = `${dayIdx}-${act.activity_id || act.name}-${idx}`;
                    const isSelected = selectedActivityKey === key;
                    const isExpanded = expandedKey === key;

                    return (
                      <li key={key} className="relative">
                        <span
                          aria-hidden="true"
                          className={`absolute -left-[23px] top-4 h-3 w-3 rounded-full border-2 border-white sm:-left-[27px] ${
                            isSelected ? "bg-[#10B981] ring-2 ring-[#10B981]/30" : "bg-[#087F8C]"
                          }`}
                        />

                        {idx > 0 && (
                          <div className="mb-2 inline-flex items-center gap-1.5 rounded-lg bg-slate-100 px-2.5 py-1 text-[11px] font-medium text-[#64748B]">
                            <Car className="h-3 w-3 text-[#087F8C]" aria-hidden="true" />
                            {act.travel_time_from_prev_min > 0
                              ? `Est. ${act.travel_time_from_prev_min} min transit from previous stop`
                              : "Same area or transit duration unavailable"}
                          </div>
                        )}

                        <div
                          onClick={() => onSelectActivity(act, key)}
                          className={`cursor-pointer rounded-xl border bg-white p-4 transition-all ${
                            isSelected
                              ? "border-[#087F8C] ring-2 ring-[#087F8C]/20 shadow-sm"
                              : "border-slate-200 hover:border-slate-300"
                          }`}
                        >
                          <div className="flex flex-col justify-between gap-2 sm:flex-row sm:items-start">
                            <div className="space-y-1">
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="inline-flex items-center gap-1 text-xs font-semibold text-[#087F8C]">
                                  <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                                  {formatMinutesToTime(act.start_min)} – {formatMinutesToTime(act.end_min)}
                                </span>
                                <span className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium capitalize text-[#102A43]">
                                  {getCategoryIcon(act.category)}
                                  {act.category.replace(/_/g, " ")}
                                </span>
                                <StatusBadge
                                  label={act.is_locked ? "Fixed" : "Flexible"}
                                  tone={act.is_locked ? "success" : "neutral"}
                                />
                              </div>

                              <h4 className="font-display text-base font-bold text-[#102A43]">
                                {act.name}
                              </h4>

                              <div className="flex flex-wrap items-center gap-3 text-xs text-[#64748B]">
                                <span className="inline-flex items-center gap-1">
                                  {act.is_outdoor ? (
                                    <Sun className="h-3.5 w-3.5 text-[#F59E0B]" aria-hidden="true" />
                                  ) : (
                                    <CloudRain className="h-3.5 w-3.5 text-[#087F8C]" aria-hidden="true" />
                                  )}
                                  {act.is_outdoor ? "Outdoor (weather-sensitive)" : "Indoor"}
                                </span>
                                <span>•</span>
                                <span>{act.duration_min} min</span>
                                {act.lat !== 0 && act.lon !== 0 && (
                                  <>
                                    <span>•</span>
                                    <span className="inline-flex items-center gap-1">
                                      <MapPin className="h-3 w-3" aria-hidden="true" />
                                      Mapped
                                    </span>
                                  </>
                                )}
                              </div>
                            </div>

                            <div className="flex items-center justify-between gap-3 sm:flex-col sm:items-end">
                              <span className="font-display text-sm font-bold text-[#102A43]">
                                {act.cost_total_minor === 0
                                  ? "Free"
                                  : formatMinorCurrency(act.cost_total_minor, act.currency)}
                              </span>
                              <div className="flex items-center gap-2">
                                <DataProvenanceBadge provenance={act.provenance} />
                                <button
                                  type="button"
                                  aria-expanded={isExpanded}
                                  aria-label={`Toggle details for ${act.name}`}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setExpandedKey(isExpanded ? null : key);
                                  }}
                                  className="rounded-md p-1 text-[#64748B] hover:bg-slate-100 hover:text-[#102A43]"
                                >
                                  {isExpanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                                </button>
                              </div>
                            </div>
                          </div>

                          {isExpanded && (
                            <div className="mt-3 grid gap-2 border-t border-slate-100 pt-3 text-xs text-[#64748B] sm:grid-cols-3">
                              <div>
                                <span className="font-semibold text-[#102A43]">Cost basis:</span> Group total
                              </div>
                              <div>
                                <span className="font-semibold text-[#102A43]">Coordinates:</span>{" "}
                                {act.lat && act.lon ? `${act.lat.toFixed(4)}, ${act.lon.toFixed(4)}` : "Unavailable"}
                              </div>
                              <div className="flex items-center gap-1">
                                <Lock className="h-3 w-3" aria-hidden="true" />
                                <span>{act.is_locked ? "Protected from auto-rescheduling" : "Can adapt if disrupted"}</span>
                              </div>
                            </div>
                          )}
                        </div>
                      </li>
                    );
                  })}
                </ol>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
