import React from "react";
import type { DataProvenance } from "@/lib/types";

export function StatusBadge({
  label,
  tone = "neutral",
}: {
  label: string;
  tone?: "neutral" | "success" | "warning" | "danger" | "info";
}) {
  const styles: Record<string, string> = {
    neutral: "bg-slate-100 text-slate-700 border-slate-200",
    success: "bg-[#ECFDF5] text-[#065F46] border-[#A7F3D0]",
    warning: "bg-[#FFFBEB] text-[#92400E] border-[#FDE68A]",
    danger: "bg-[#FEF2F2] text-[#991B1B] border-[#FECACA]",
    info: "bg-[#E6F4F5] text-[#087F8C] border-[#B2DFE4]",
  };
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${styles[tone]}`}
    >
      {label}
    </span>
  );
}

export function DataProvenanceBadge({
  provenance,
  isDemo = false,
}: {
  provenance: DataProvenance | string;
  isDemo?: boolean;
}) {
  const labels: Record<string, { text: string; tone: "neutral" | "info" | "warning" | "success" }> = {
    curated: { text: "Curated", tone: "info" },
    estimated: { text: "Estimated", tone: "warning" },
    simulated: { text: "Simulated", tone: "warning" },
    cached: { text: "Cached", tone: "neutral" },
    live: { text: "Live", tone: "success" },
  };
  const cfg = labels[provenance] || { text: provenance, tone: "neutral" };
  return (
    <div className="inline-flex items-center gap-1.5">
      {isDemo && <StatusBadge label="Sample Demo" tone="info" />}
      <StatusBadge label={cfg.text} tone={cfg.tone} />
    </div>
  );
}
