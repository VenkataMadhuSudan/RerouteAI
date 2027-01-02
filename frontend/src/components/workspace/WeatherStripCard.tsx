"use client";

import React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Cloud,
  CloudRain,
  CloudSun,
  FlaskConical,
  Sun,
  Wind,
} from "lucide-react";
import type { TripWeatherReport } from "@/lib/types";
import { StatusBadge } from "@/components/ui/Badges";

function getWeatherIcon(code?: number | null, severe?: boolean) {
  if (severe || (code !== null && code !== undefined && code >= 61)) {
    return <CloudRain className="h-5 w-5 text-[#087F8C]" aria-hidden="true" />;
  }
  if (code !== null && code !== undefined && code >= 2 && code <= 48) {
    return <Cloud className="h-5 w-5 text-[#64748B]" aria-hidden="true" />;
  }
  if (code === 1) {
    return <CloudSun className="h-5 w-5 text-[#F59E0B]" aria-hidden="true" />;
  }
  return <Sun className="h-5 w-5 text-[#F59E0B]" aria-hidden="true" />;
}

export function WeatherStripCard({
  weather,
  tripId,
}: {
  weather?: TripWeatherReport | null;
  tripId: string;
}) {
  if (!weather) return null;

  const hasForecast =
    weather.horizon_status === "available_forecast" && weather.daily_forecasts.length > 0;
  const flaggedAdvisories = weather.advisories.filter(
    (a) => a.concern_level === "high_concern" || a.concern_level === "moderate_concern",
  );

  return (
    <section
      aria-label="Destination weather overview"
      className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs sm:px-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <CloudSun className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
          <h2 className="font-display text-sm font-bold text-[#102A43]">
            Weather outlook — {weather.destination}
          </h2>
          {hasForecast ? (
            <StatusBadge
              label={weather.cached ? "Cached forecast" : "Live forecast"}
              tone="info"
            />
          ) : (
            <StatusBadge label="Forecast unavailable yet" tone="neutral" />
          )}
        </div>
        <span className="text-[11px] text-[#64748B]">{weather.attribution}</span>
      </div>

      {!hasForecast ? (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-dashed border-slate-200 bg-[#F8FAF9] px-4 py-3 text-xs text-[#64748B]">
          <p>
            {weather.horizon_message ||
              "Weather forecasts for this trip aren't available yet. Check again closer to your travel dates."}
          </p>
          <Link
            href={`/trips/${tripId}/simulate`}
            className="inline-flex items-center gap-1.5 font-semibold text-[#087F8C] hover:underline"
          >
            <FlaskConical className="h-3.5 w-3.5" aria-hidden="true" />
            Simulate weather in What-if Lab
          </Link>
        </div>
      ) : (
        <div className="mt-3 space-y-3">
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
            {weather.daily_forecasts.slice(0, 5).map((day) => {
              const dt = new Date(`${day.date}T00:00:00Z`);
              const label = dt.toLocaleDateString("en-GB", {
                weekday: "short",
                day: "numeric",
                month: "short",
                timeZone: "UTC",
              });
              return (
                <div
                  key={day.date}
                  className={`rounded-xl border p-3 text-xs ${
                    day.is_severe_rain
                      ? "border-amber-200 bg-[#FFFBEB]/60"
                      : "border-slate-200 bg-[#F8FAF9]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-semibold text-[#102A43]">{label}</span>
                    {getWeatherIcon(day.weather_code, day.is_severe_rain)}
                  </div>
                  <p className="mt-1 font-display text-sm font-bold text-[#102A43]">
                    {day.temp_max_c !== null && day.temp_max_c !== undefined
                      ? `${Math.round(day.temp_max_c)}°C`
                      : "—"}
                    {day.temp_min_c !== null && day.temp_min_c !== undefined && (
                      <span className="ml-1 text-xs font-normal text-[#64748B]">
                        / {Math.round(day.temp_min_c)}°
                      </span>
                    )}
                  </p>
                  <p className="mt-0.5 truncate text-[11px] text-[#64748B]">{day.condition_label}</p>
                  <div className="mt-1 flex items-center gap-2 text-[11px] text-[#64748B]">
                    <span>{day.precipitation_prob_pct ?? 0}% rain</span>
                    {day.wind_speed_max_kmh !== null && day.wind_speed_max_kmh !== undefined && (
                      <span className="inline-flex items-center gap-0.5">
                        <Wind className="h-3 w-3" aria-hidden="true" />
                        {Math.round(day.wind_speed_max_kmh)}
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          {flaggedAdvisories.length > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-[#FFFBEB] px-3.5 py-2.5 text-xs text-[#92400E]">
              <div className="flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>
                  <strong>{flaggedAdvisories.length} outdoor activity advisory:</strong>{" "}
                  {flaggedAdvisories[0].activity_name} — {flaggedAdvisories[0].advisory_summary}
                </span>
              </div>
              <Link
                href={`/trips/${tripId}/simulate`}
                className="font-bold underline hover:text-[#102A43]"
              >
                Test indoor backup →
              </Link>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
