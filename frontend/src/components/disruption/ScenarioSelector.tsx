"use client";

import React, { useMemo, useState } from "react";
import {
  Ban,
  Building2,
  CloudRain,
  Clock,
  FlaskConical,
  Heart,
  Play,
  Sliders,
  Timer,
  Train,
  Wallet,
} from "lucide-react";
import type { DisruptionEventRequest, DisruptionType, TripDigitalTwin } from "@/lib/types";
import { formatMinorCurrency, formatMinutesToTime } from "@/lib/currency";
import { PrimaryButton } from "@/components/ui/Buttons";
import { StatusBadge } from "@/components/ui/Badges";

const SCENARIO_TABS: Array<{ type: DisruptionType; label: string; icon: React.ReactNode }> = [
  { type: "transport_delay", label: "Transport delay", icon: <Train className="h-3.5 w-3.5" /> },
  { type: "transport_cancellation", label: "Transport cancel", icon: <Ban className="h-3.5 w-3.5" /> },
  { type: "weather_disruption", label: "Weather", icon: <CloudRain className="h-3.5 w-3.5" /> },
  { type: "activity_cancellation", label: "Cancel activity", icon: <Ban className="h-3.5 w-3.5" /> },
  { type: "venue_closure", label: "Venue closure", icon: <Building2 className="h-3.5 w-3.5" /> },
  { type: "budget_reduction", label: "Budget cut", icon: <Wallet className="h-3.5 w-3.5" /> },
  { type: "activity_overrun", label: "Overrun", icon: <Timer className="h-3.5 w-3.5" /> },
  { type: "preference_change", label: "Preferences", icon: <Heart className="h-3.5 w-3.5" /> },
];

const INTEREST_OPTIONS = [
  "nature",
  "beaches",
  "adventure",
  "culture",
  "history",
  "food",
  "shopping",
  "relaxation",
];

function formatShiftedIsoTime(isoStr: string, addMinutes: number): string {
  const base = new Date(isoStr);
  if (Number.isNaN(base.getTime())) return "Unknown";
  const shifted = new Date(base.getTime() + addMinutes * 60000);
  const dayDiff = Math.floor(
    (Date.UTC(shifted.getUTCFullYear(), shifted.getUTCMonth(), shifted.getUTCDate()) -
      Date.UTC(base.getUTCFullYear(), base.getUTCMonth(), base.getUTCDate())) /
      86400000,
  );
  const timeStr = shifted.toLocaleTimeString("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  });
  return dayDiff > 0 ? `${timeStr} UTC (+${dayDiff}d)` : `${timeStr} UTC`;
}

export function ScenarioSelector({
  twin,
  onRunSimulation,
  isSimulating,
}: {
  twin: TripDigitalTwin;
  onRunSimulation: (event: DisruptionEventRequest) => void;
  isSimulating: boolean;
}) {
  const transports = twin.transportation_bookings;
  const activities = twin.scheduled_activities;
  const currency = twin.trip.currency;

  const [scenarioType, setScenarioType] = useState<DisruptionType>("transport_delay");
  const [selectedTransportId, setSelectedTransportId] = useState<string>(transports[0]?.id || "");
  const [delayMinutes, setDelayMinutes] = useState<number>(360);

  const [selectedDay, setSelectedDay] = useState<number>(
    twin.trip.duration_days > 1 ? 1 : 0,
  );
  const [confirmedClosure, setConfirmedClosure] = useState<boolean>(true);

  const [selectedActivityId, setSelectedActivityId] = useState<string>(
    activities[0]?.activity_id || "",
  );
  const [extraDurationMin, setExtraDurationMin] = useState<number>(90);

  const defaultReducedMajor = Math.max(
    0,
    Math.round((twin.trip.total_budget_minor - 500000) / 100),
  );
  const [newBudgetMajor, setNewBudgetMajor] = useState<number>(defaultReducedMajor);

  const [newInterests, setNewInterests] = useState<string[]>(
    twin.preferences?.interests || ["nature", "culture"],
  );

  const selectedTransport = useMemo(
    () => transports.find((t) => t.id === selectedTransportId) || transports[0] || null,
    [transports, selectedTransportId],
  );
  const selectedActivity = useMemo(
    () => activities.find((a) => a.activity_id === selectedActivityId) || activities[0] || null,
    [activities, selectedActivityId],
  );
  const dayOutdoorActivities = useMemo(
    () => activities.filter((a) => a.day_index === selectedDay && a.is_outdoor),
    [activities, selectedDay],
  );

  const currentBudgetMajor = Math.round(twin.trip.total_budget_minor / 100);
  const newBudgetMinor = Math.max(0, Math.round(newBudgetMajor * 100));
  const budgetCutMinor = Math.max(0, twin.trip.total_budget_minor - newBudgetMinor);

  const canRun = useMemo(() => {
    if (scenarioType === "transport_delay" || scenarioType === "transport_cancellation") {
      return Boolean(selectedTransport);
    }
    if (
      scenarioType === "activity_cancellation" ||
      scenarioType === "venue_closure" ||
      scenarioType === "activity_overrun"
    ) {
      return Boolean(selectedActivity);
    }
    if (scenarioType === "preference_change") {
      return newInterests.length > 0;
    }
    return true;
  }, [scenarioType, selectedTransport, selectedActivity, newInterests.length]);

  const buildEvent = (): DisruptionEventRequest => {
    switch (scenarioType) {
      case "transport_delay":
        return {
          disruption_type: "transport_delay",
          target_id: selectedTransport?.id,
          delay_minutes: delayMinutes,
          description: `${selectedTransport?.title || "Transport"} delayed by ${delayMinutes} minutes`,
          provenance: "simulated",
        };
      case "transport_cancellation":
        return {
          disruption_type: "transport_cancellation",
          target_id: selectedTransport?.id,
          description: `Simulated cancellation of ${selectedTransport?.title || "transport booking"}`,
          provenance: "simulated",
        };
      case "weather_disruption":
        return {
          disruption_type: "weather_disruption",
          affected_day_index: selectedDay,
          confirmed_closure: confirmedClosure,
          description: confirmedClosure
            ? `Simulated heavy rainfall closes outdoor activities on Day ${selectedDay + 1}`
            : `Simulated weather advisory on Day ${selectedDay + 1}`,
          provenance: "simulated",
        };
      case "activity_cancellation":
        return {
          disruption_type: "activity_cancellation",
          target_id: selectedActivity?.activity_id || undefined,
          description: `Simulated cancellation of ${selectedActivity?.name || "scheduled activity"}`,
          provenance: "simulated",
        };
      case "venue_closure":
        return {
          disruption_type: "venue_closure",
          target_id: selectedActivity?.activity_id || undefined,
          confirmed_closure: true,
          description: `Simulated venue closure for ${selectedActivity?.name || "selected venue"}`,
          provenance: "simulated",
        };
      case "budget_reduction":
        return {
          disruption_type: "budget_reduction",
          new_budget_minor: newBudgetMinor,
          budget_reduction_minor: budgetCutMinor,
          description: `Simulated budget reduction to ${formatMinorCurrency(newBudgetMinor, currency)}`,
          provenance: "simulated",
        };
      case "activity_overrun":
        return {
          disruption_type: "activity_overrun",
          target_id: selectedActivity?.activity_id || undefined,
          extra_duration_min: extraDurationMin,
          description: `${selectedActivity?.name || "Activity"} overruns by ${extraDurationMin} minutes`,
          provenance: "simulated",
        };
      case "preference_change":
        return {
          disruption_type: "preference_change",
          new_interests: newInterests,
          description: `Simulated preference change to: ${newInterests.join(", ")}`,
          provenance: "simulated",
        };
    }
  };

  // Preset availability checks (no hardcoded DB IDs)
  const hasTransport = transports.length > 0;
  const hasDay2Outdoor =
    twin.trip.duration_days >= 2 && activities.some((a) => a.day_index === 1 && a.is_outdoor);
  const canCut5k = twin.trip.total_budget_minor >= 500000;

  const applyPreset = (preset: "train_6h" | "rain_day2" | "budget_5k") => {
    if (preset === "train_6h" && transports[0]) {
      setScenarioType("transport_delay");
      setSelectedTransportId(transports[0].id);
      setDelayMinutes(360);
      onRunSimulation({
        disruption_type: "transport_delay",
        target_id: transports[0].id,
        delay_minutes: 360,
        description: `${transports[0].title} delayed by 6 hours (360 min)`,
        provenance: "simulated",
      });
    } else if (preset === "rain_day2" && hasDay2Outdoor) {
      setScenarioType("weather_disruption");
      setSelectedDay(1);
      setConfirmedClosure(true);
      onRunSimulation({
        disruption_type: "weather_disruption",
        affected_day_index: 1,
        confirmed_closure: true,
        description: "Simulated heavy rainfall closes outdoor activities on Day 2",
        provenance: "simulated",
      });
    } else if (preset === "budget_5k" && canCut5k) {
      const targetMinor = twin.trip.total_budget_minor - 500000;
      setScenarioType("budget_reduction");
      setNewBudgetMajor(Math.round(targetMinor / 100));
      onRunSimulation({
        disruption_type: "budget_reduction",
        new_budget_minor: targetMinor,
        budget_reduction_minor: 500000,
        description: `Reduce trip budget by ${formatMinorCurrency(500000, currency)}`,
        provenance: "simulated",
      });
    }
  };

  return (
    <div className="space-y-5 rounded-3xl border border-slate-200 bg-white p-5 shadow-xs sm:p-6">
      {/* ONE-CLICK DEMO PRESETS */}
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-display text-base font-bold text-[#102A43]">
            <FlaskConical className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
            Quick disruption presets
          </h2>
          <StatusBadge label="Simulated on isolated copy" tone="info" />
        </div>
        <div className="mt-3 grid gap-2.5 sm:grid-cols-3">
          <button
            type="button"
            disabled={!hasTransport || isSimulating}
            onClick={() => applyPreset("train_6h")}
            className="flex flex-col items-start rounded-2xl border border-slate-200 bg-[#F8FAF9] p-3.5 text-left transition-colors hover:border-[#087F8C] hover:bg-[#E6F4F5]/40 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#102A43]">
              <Train className="h-3.5 w-3.5 text-[#087F8C]" />
              Train delayed 6 hours
            </span>
            <span className="mt-1 text-[11px] text-[#64748B]">
              {hasTransport ? transports[0].title : "No transport booking on this trip"}
            </span>
          </button>

          <button
            type="button"
            disabled={!hasDay2Outdoor || isSimulating}
            onClick={() => applyPreset("rain_day2")}
            className="flex flex-col items-start rounded-2xl border border-slate-200 bg-[#F8FAF9] p-3.5 text-left transition-colors hover:border-[#087F8C] hover:bg-[#E6F4F5]/40 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#102A43]">
              <CloudRain className="h-3.5 w-3.5 text-[#087F8C]" />
              Heavy rain on Day 2
            </span>
            <span className="mt-1 text-[11px] text-[#64748B]">
              {hasDay2Outdoor ? "Closes Day 2 outdoor activities" : "No Day 2 outdoor activities"}
            </span>
          </button>

          <button
            type="button"
            disabled={!canCut5k || isSimulating}
            onClick={() => applyPreset("budget_5k")}
            className="flex flex-col items-start rounded-2xl border border-slate-200 bg-[#F8FAF9] p-3.5 text-left transition-colors hover:border-[#087F8C] hover:bg-[#E6F4F5]/40 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <span className="inline-flex items-center gap-1.5 text-xs font-bold text-[#102A43]">
              <Wallet className="h-3.5 w-3.5 text-[#087F8C]" />
              Budget cut by ₹5,000
            </span>
            <span className="mt-1 text-[11px] text-[#64748B]">
              {canCut5k
                ? `Test ${formatMinorCurrency(twin.trip.total_budget_minor - 500000, currency)} cap`
                : "Trip budget below ₹5,000"}
            </span>
          </button>
        </div>
      </div>

      {/* SCENARIO TYPE TABS */}
      <div>
        <p className="mb-2 text-xs font-bold uppercase tracking-wider text-[#64748B]">
          Custom scenario parameters
        </p>
        <div role="tablist" aria-label="Disruption scenario type" className="flex flex-wrap gap-1.5">
          {SCENARIO_TABS.map((tab) => (
            <button
              key={tab.type}
              type="button"
              role="tab"
              aria-selected={scenarioType === tab.type}
              onClick={() => setScenarioType(tab.type)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold transition-colors ${
                scenarioType === tab.type
                  ? "bg-[#102A43] text-white"
                  : "border border-slate-200 bg-white text-[#64748B] hover:text-[#102A43]"
              }`}
            >
              {tab.icon}
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* SCENARIO-SPECIFIC CONTROLS */}
      <div className="rounded-2xl border border-slate-200 bg-[#F8FAF9] p-4">
        {(scenarioType === "transport_delay" || scenarioType === "transport_cancellation") && (
          <div className="space-y-4">
            {transports.length === 0 ? (
              <p className="text-sm text-[#64748B]">
                No transportation bookings are attached to this trip yet.
              </p>
            ) : (
              <>
                <div>
                  <label htmlFor="transport-select" className="block text-xs font-semibold text-[#102A43]">
                    Transportation booking
                  </label>
                  <select
                    id="transport-select"
                    value={selectedTransport?.id || ""}
                    onChange={(e) => setSelectedTransportId(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-[#102A43]"
                  >
                    {transports.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.title} ({t.origin} → {t.destination})
                      </option>
                    ))}
                  </select>
                </div>

                {selectedTransport && (
                  <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-3 text-xs sm:grid-cols-2">
                    <div>
                      <span className="text-[#64748B]">Original departure</span>
                      <p className="font-semibold text-[#102A43]">
                        {formatShiftedIsoTime(selectedTransport.start_at, 0)}
                      </p>
                    </div>
                    <div>
                      <span className="text-[#64748B]">Original arrival</span>
                      <p className="font-semibold text-[#102A43]">
                        {formatShiftedIsoTime(selectedTransport.end_at, 0)}
                      </p>
                    </div>
                  </div>
                )}

                {scenarioType === "transport_delay" && (
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label htmlFor="delay-slider" className="text-xs font-semibold text-[#102A43]">
                        Delay duration (minutes)
                      </label>
                      <input
                        id="delay-input"
                        type="number"
                        min={15}
                        max={1440}
                        step={15}
                        value={delayMinutes}
                        onChange={(e) => setDelayMinutes(Math.max(0, Number(e.target.value) || 0))}
                        aria-label="Delay minutes exact input"
                        className="w-24 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-right text-sm font-semibold text-[#102A43]"
                      />
                    </div>
                    <input
                      id="delay-slider"
                      type="range"
                      min={30}
                      max={720}
                      step={30}
                      value={Math.min(720, delayMinutes)}
                      onChange={(e) => setDelayMinutes(Number(e.target.value))}
                      className="w-full accent-[#087F8C]"
                    />
                    {selectedTransport && (
                      <p className="flex items-center gap-1.5 text-xs font-medium text-[#087F8C]">
                        <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                        Revised arrival estimate:{" "}
                        <strong>{formatShiftedIsoTime(selectedTransport.end_at, delayMinutes)}</strong>
                      </p>
                    )}
                  </div>
                )}

                {scenarioType === "transport_cancellation" && (
                  <p className="text-xs text-[#92400E]">
                    Simulated impact only — this never cancels an external carrier reservation.
                  </p>
                )}
              </>
            )}
          </div>
        )}

        {scenarioType === "weather_disruption" && (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="weather-day" className="block text-xs font-semibold text-[#102A43]">
                  Trip day
                </label>
                <select
                  id="weather-day"
                  value={selectedDay}
                  onChange={(e) => setSelectedDay(Number(e.target.value))}
                  className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-[#102A43]"
                >
                  {Array.from({ length: twin.trip.duration_days }, (_, i) => (
                    <option key={i} value={i}>
                      Day {i + 1}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <span className="block text-xs font-semibold text-[#102A43]">Severity</span>
                <div className="mt-1 flex gap-2">
                  <button
                    type="button"
                    onClick={() => setConfirmedClosure(true)}
                    className={`flex-1 rounded-xl border px-3 py-2 text-xs font-semibold ${
                      confirmedClosure
                        ? "border-[#087F8C] bg-[#087F8C] text-white"
                        : "border-slate-300 bg-white text-[#64748B]"
                    }`}
                  >
                    Simulated closure
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmedClosure(false)}
                    className={`flex-1 rounded-xl border px-3 py-2 text-xs font-semibold ${
                      !confirmedClosure
                        ? "border-[#087F8C] bg-[#087F8C] text-white"
                        : "border-slate-300 bg-white text-[#64748B]"
                    }`}
                  >
                    Advisory only
                  </button>
                </div>
              </div>
            </div>
            <p className="text-xs text-[#64748B]">
              Affected outdoor activities on Day {selectedDay + 1}:{" "}
              <strong className="text-[#102A43]">
                {dayOutdoorActivities.length > 0
                  ? dayOutdoorActivities.map((a) => a.name).join(", ")
                  : "None scheduled"}
              </strong>
            </p>
          </div>
        )}

        {(scenarioType === "activity_cancellation" ||
          scenarioType === "venue_closure" ||
          scenarioType === "activity_overrun") && (
          <div className="space-y-3">
            {activities.length === 0 ? (
              <p className="text-sm text-[#64748B]">
                Generate and activate an itinerary first to simulate activity-level disruptions.
              </p>
            ) : (
              <>
                <div>
                  <label htmlFor="activity-select" className="block text-xs font-semibold text-[#102A43]">
                    Scheduled activity
                  </label>
                  <select
                    id="activity-select"
                    value={selectedActivity?.activity_id || ""}
                    onChange={(e) => setSelectedActivityId(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-[#102A43]"
                  >
                    {activities.map((a, idx) => (
                      <option key={`${a.activity_id}-${idx}`} value={a.activity_id || ""}>
                        Day {a.day_index + 1}: {a.name} ({formatMinutesToTime(a.start_min)})
                      </option>
                    ))}
                  </select>
                </div>
                {selectedActivity && (
                  <p className="text-xs text-[#64748B]">
                    Current slot: Day {selectedActivity.day_index + 1}, {formatMinutesToTime(selectedActivity.start_min)} –{" "}
                    {formatMinutesToTime(selectedActivity.end_min)} •{" "}
                    {formatMinorCurrency(selectedActivity.cost_total_minor, currency)}
                  </p>
                )}
                {scenarioType === "activity_overrun" && (
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between text-xs font-semibold text-[#102A43]">
                      <label htmlFor="overrun-slider">Extra duration (minutes)</label>
                      <span>+{extraDurationMin} min</span>
                    </div>
                    <input
                      id="overrun-slider"
                      type="range"
                      min={15}
                      max={240}
                      step={15}
                      value={extraDurationMin}
                      onChange={(e) => setExtraDurationMin(Number(e.target.value))}
                      className="w-full accent-[#087F8C]"
                    />
                    {selectedActivity && (
                      <p className="text-xs font-medium text-[#087F8C]">
                        Expected revised end time:{" "}
                        <strong>{formatMinutesToTime(selectedActivity.end_min + extraDurationMin)}</strong>
                      </p>
                    )}
                  </div>
                )}
              </>
            )}
          </div>
        )}

        {scenarioType === "budget_reduction" && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label htmlFor="budget-input" className="text-xs font-semibold text-[#102A43]">
                Revised total group budget ({currency})
              </label>
              <input
                id="budget-input"
                type="number"
                min={0}
                max={currentBudgetMajor}
                step={500}
                value={newBudgetMajor}
                onChange={(e) => setNewBudgetMajor(Math.max(0, Number(e.target.value) || 0))}
                className="w-32 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-right text-sm font-semibold text-[#102A43]"
              />
            </div>
            <input
              type="range"
              aria-label="Revised budget slider"
              min={0}
              max={currentBudgetMajor}
              step={500}
              value={Math.min(currentBudgetMajor, newBudgetMajor)}
              onChange={(e) => setNewBudgetMajor(Number(e.target.value))}
              className="w-full accent-[#087F8C]"
            />
            <div className="flex flex-wrap justify-between gap-2 text-xs text-[#64748B]">
              <span>Current: {formatMinorCurrency(twin.trip.total_budget_minor, currency)}</span>
              <span className="font-semibold text-[#102A43]">
                Reduction: -{formatMinorCurrency(budgetCutMinor, currency)}
              </span>
              <span>
                Protected reserve:{" "}
                {formatMinorCurrency(twin.budget_summary.protected_emergency_reserve_minor, currency)}
              </span>
            </div>
          </div>
        )}

        {scenarioType === "preference_change" && (
          <div className="space-y-2">
            <span className="flex items-center gap-1.5 text-xs font-semibold text-[#102A43]">
              <Sliders className="h-3.5 w-3.5 text-[#087F8C]" />
              Select simulated interests (does not modify saved trip preferences)
            </span>
            <div className="flex flex-wrap gap-2">
              {INTEREST_OPTIONS.map((tag) => {
                const active = newInterests.includes(tag);
                return (
                  <button
                    key={tag}
                    type="button"
                    onClick={() =>
                      setNewInterests((prev) =>
                        prev.includes(tag) ? prev.filter((x) => x !== tag) : [...prev, tag],
                      )
                    }
                    className={`rounded-full border px-3 py-1 text-xs font-semibold capitalize ${
                      active
                        ? "border-[#087F8C] bg-[#087F8C] text-white"
                        : "border-slate-300 bg-white text-[#64748B]"
                    }`}
                  >
                    {tag}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-[#64748B]">
          Simulations run on an isolated Trip Digital Twin snapshot and never modify your active plan.
        </p>
        <PrimaryButton
          onClick={() => onRunSimulation(buildEvent())}
          isLoading={isSimulating}
          disabled={!canRun}
        >
          <Play className="h-4 w-4" aria-hidden="true" />
          Run simulation
        </PrimaryButton>
      </div>
    </div>
  );
}
