"use client";

import React from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { AppShell, ResponsiveContainer } from "@/components/ui/Layout";
import { TripWizard } from "@/components/wizard/TripWizard";

export default function NewTripPage() {
  return (
    <AppShell>
      <section className="py-10 sm:py-14">
        <ResponsiveContainer>
          <div className="mx-auto mb-6 max-w-3xl">
            <Link
              href="/#my-trips"
              className="inline-flex items-center gap-1.5 text-sm font-medium text-[#64748B] hover:text-[#102A43]"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              Back to trips
            </Link>
            <h1 className="mt-3 font-display text-3xl font-extrabold text-[#102A43]">
              Plan a new trip
            </h1>
          </div>
          <TripWizard />
        </ResponsiveContainer>
      </section>
    </AppShell>
  );
}
