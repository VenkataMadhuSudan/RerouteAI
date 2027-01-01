"use client";

import React, { useState } from "react";
import { ChevronDown, ChevronUp, Info, ShieldAlert } from "lucide-react";
import type { TripHealthAssessment } from "@/lib/types";
import { StatusBadge } from "@/components/ui/Badges";

export function TripReadinessCard({ health }: { health: TripHealthAssessment }) {
  const [expanded, setExpanded] = useState(false);

  const score = Math.round(health.overall_score);
  const tone =
    health.assessment_status === "incomplete"
      ? "warning"
      : score >= 75
      ? "success"
      : score >= 50
      ? "warning"
      : "danger";

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-4">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-[#E6F4F5] font-display text-xl font-extrabold text-[#102A43]">
            {score}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h3 className="font-display text-base font-bold text-[#102A43]">Trip readiness</h3>
              <StatusBadge
                label={
                  health.assessment_status === "complete"
                    ? "Ready"
                    : health.assessment_status === "provisional"
                    ? "Provisional"
                    : "Incomplete"
                }
                tone={tone}
              />
            </div>
            <p className="mt-0.5 text-xs text-[#64748B]">
              Score out of 100 based on budget buffer, schedule fit, risks, and backup options.
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => setExpanded((e) => !e)}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-semibold text-[#102A43] hover:bg-slate-50"
        >
          {expanded ? "Hide breakdown" : "View breakdown"}
          {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
        </button>
      </div>

      {expanded && (
        <div className="mt-4 space-y-4 border-t border-slate-100 pt-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {health.components.map((comp) => (
              <div key={comp.name} className="rounded-xl bg-[#F8FAF9] p-3">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold capitalize text-[#102A43]">
                    {comp.name.replace(/_/g, " ")}
                  </span>
                  <span className="font-bold text-[#087F8C]">{Math.round(comp.raw_score)}/100</span>
                </div>
                <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-200">
                  <div
                    className="h-full rounded-full bg-[#087F8C]"
                    style={{ width: `${Math.min(100, Math.max(0, comp.raw_score))}%` }}
                  />
                </div>
                <p className="mt-1.5 text-[11px] text-[#64748B]">
                  {comp.evaluated ? comp.observations[0] : "Pending data"}
                </p>
              </div>
            ))}
          </div>

          {health.missing_information.length > 0 && (
            <div className="flex items-start gap-2 rounded-xl bg-[#FFFBEB] p-3 text-xs text-[#92400E]">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-semibold">Missing information affecting readiness:</p>
                <ul className="mt-1 list-disc pl-4">
                  {health.missing_information.map((m, i) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          <p className="flex items-center gap-1.5 text-[11px] text-[#64748B]">
            <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{health.disclaimer}</span>
          </p>
        </div>
      )}
    </div>
  );
}
