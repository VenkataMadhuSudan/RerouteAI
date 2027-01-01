import React from "react";
import Link from "next/link";

export function BrandLogo({ showTagline = false }: { showTagline?: boolean }) {
  return (
    <Link href="/" className="group inline-flex items-center gap-2.5 focus-visible:outline-none">
      <svg
        width="34"
        height="34"
        viewBox="0 0 36 36"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="shrink-0 transition-transform duration-200 group-hover:scale-105"
      >
        <rect width="36" height="36" rx="10" fill="#102A43" />
        <path
          d="M9 24C12.5 24 13.5 14 18 14C22.5 14 23.5 22 27 12"
          stroke="#10B981"
          strokeWidth="2.4"
          strokeLinecap="round"
        />
        <path
          d="M9 24C14 24 16 19 20 19C23 19 25 21 27 21"
          stroke="#087F8C"
          strokeWidth="2"
          strokeLinecap="round"
          strokeDasharray="2.5 3"
        />
        <circle cx="9" cy="24" r="2.5" fill="#FFFFFF" />
        <circle cx="27" cy="12" r="2.5" fill="#10B981" />
      </svg>
      <div className="flex flex-col">
        <span className="font-display text-lg font-bold tracking-tight text-[#102A43]">
          Reroute <span className="text-[#087F8C]">AI</span>
        </span>
        {showTagline && (
          <span className="text-[11px] font-medium text-[#64748B]">
            Your plans change. Your trip adapts.
          </span>
        )}
      </div>
    </Link>
  );
}
