"use client";

import React from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { motion } from "framer-motion";
import {
  ArrowRight,
  CalendarCheck2,
  Compass,
  GitCompare,
  MessageSquareText,
  ShieldCheck,
  SlidersHorizontal,
  TrainFront,
  Wallet,
} from "lucide-react";
import { apiClient, ApiError } from "@/lib/api";
import { useToast } from "@/components/providers/QueryProvider";
import { AppShell, ResponsiveContainer } from "@/components/ui/Layout";
import { PrimaryButton, SecondaryButton, DarkOutlineButton } from "@/components/ui/Buttons";
import { StatusBadge } from "@/components/ui/Badges";
import { MyTripsSection } from "@/components/landing/MyTripsSection";

export default function LandingPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const demoMutation = useMutation({
    mutationFn: () => apiClient.loadKeralaDemo(),
    onSuccess: (twin) => {
      queryClient.invalidateQueries({ queryKey: ["trips"] });
      router.push(`/trips/${twin.trip.id}`);
    },
    onError: (err) => {
      pushToast({
        variant: "error",
        title: "Could not load Kerala demo",
        description:
          err instanceof ApiError
            ? err.message
            : "Ensure the Reroute AI backend server is running on port 8000.",
      });
    },
  });

  const handleExploreDemo = () => {
    if (!demoMutation.isPending) {
      demoMutation.mutate();
    }
  };

  return (
    <AppShell onExploreDemo={handleExploreDemo} isDemoLoading={demoMutation.isPending}>
      {/* HERO SECTION */}
      <section className="relative overflow-hidden bg-white pb-16 pt-10 sm:pb-24 sm:pt-14">
        <ResponsiveContainer>
          <div className="grid items-center gap-10 lg:grid-cols-12 lg:gap-12">
            <motion.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35 }}
              className="lg:col-span-6"
            >
              <StatusBadge label="Adaptive Travel Intelligence" tone="info" />
              <h1 className="mt-4 font-display text-4xl font-extrabold leading-[1.12] tracking-tight text-[#102A43] sm:text-5xl">
                Your plans change.
                <br />
                <span className="text-[#087F8C]">Your trip adapts.</span>
              </h1>
              <p className="mt-5 max-w-xl text-base leading-relaxed text-[#64748B] sm:text-lg">
                An intelligent travel companion that plans your journey, responds to disruptions,
                and keeps your trip on track—without breaking confirmed bookings or your budget.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3.5">
                <Link href="/new">
                  <PrimaryButton className="px-6 py-3 text-base">
                    Plan my trip
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </PrimaryButton>
                </Link>
                <SecondaryButton
                  onClick={handleExploreDemo}
                  isLoading={demoMutation.isPending}
                  className="px-6 py-3 text-base"
                >
                  Explore Kerala demo
                </SecondaryButton>
              </div>

              <div className="mt-8 flex flex-wrap gap-6 border-t border-slate-100 pt-6 text-xs font-medium text-[#64748B]">
                <span className="flex items-center gap-1.5">
                  <ShieldCheck className="h-4 w-4 text-[#10B981]" aria-hidden="true" />
                  Protects fixed bookings
                </span>
                <span className="flex items-center gap-1.5">
                  <Wallet className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
                  Exact budget & reserve tracking
                </span>
                <span className="flex items-center gap-1.5">
                  <GitCompare className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
                  You&apos;re in control of every change
                </span>
              </div>
            </motion.div>

            <motion.div
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, delay: 0.08 }}
              className="lg:col-span-6"
            >
              <div className="relative overflow-hidden rounded-3xl border border-slate-200 bg-slate-100 shadow-lg">
                <img
                  src="/images/kerala-hero.jpg"
                  alt="Kerala backwaters at golden hour with coconut palms and a traditional houseboat"
                  className="aspect-[16/10] w-full object-cover"
                />
                <div className="border-t border-slate-200 bg-white p-4 sm:p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-display text-sm font-bold text-[#102A43]">
                        Kerala 5-Day Group Escape
                      </p>
                      <p className="text-xs text-[#64748B]">
                        Hyderabad to Kerala • 5 travellers • Sample scenario preview
                      </p>
                    </div>
                    <StatusBadge label="Sample Preview" tone="warning" />
                  </div>
                </div>
              </div>
            </motion.div>
          </div>
        </ResponsiveContainer>
      </section>

      {/* HOW IT WORKS */}
      <section id="how-it-works" className="border-t border-slate-200/80 bg-[#F8FAF9] py-12 sm:py-16">
        <ResponsiveContainer>
          <div className="max-w-2xl">
            <p className="text-xs font-bold uppercase tracking-wider text-[#087F8C]">How it works</p>
            <h2 className="mt-1 font-display text-2xl font-bold text-[#102A43] sm:text-3xl">
              Plan your trip in three simple steps
            </h2>
          </div>

          <div className="mt-10 grid gap-6 md:grid-cols-3">
            {[
              {
                step: "01",
                title: "Tell us about your trip.",
                body: "Share your origin, destination, dates, group size, budget, and travel pace. We store every constraint in a structured trip record.",
                icon: <Compass className="h-5 w-5 text-[#087F8C]" aria-hidden="true" />,
              },
              {
                step: "02",
                title: "Get a personalized itinerary.",
                body: "Our constraint solver schedules activities around opening hours, estimated transit durations, fixed bookings, and your budget.",
                icon: <CalendarCheck2 className="h-5 w-5 text-[#087F8C]" aria-hidden="true" />,
              },
              {
                step: "03",
                title: "Adapt when plans change.",
                body: "Simulate delays, rain closures, or budget shifts. Review exact before-and-after changes and approve updates when ready.",
                icon: <GitCompare className="h-5 w-5 text-[#10B981]" aria-hidden="true" />,
              },
            ].map((item) => (
              <div
                key={item.step}
                className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs"
              >
                <div className="flex items-center justify-between">
                  <div className="rounded-xl bg-[#E6F4F5] p-2.5">{item.icon}</div>
                  <span className="font-display text-sm font-bold text-slate-300">{item.step}</span>
                </div>
                <h3 className="mt-4 font-display text-lg font-bold text-[#102A43]">{item.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-[#64748B]">{item.body}</p>
              </div>
            ))}
          </div>
        </ResponsiveContainer>
      </section>

      {/* INTELLIGENT RECOVERY PREVIEW */}
      <section className="border-t border-slate-200/80 bg-white py-12 sm:py-16">
        <ResponsiveContainer>
          <div className="rounded-3xl border border-slate-200 bg-[#F8FAF9] p-6 sm:p-10">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <StatusBadge label="Sample Scenario — Illustrative Preview" tone="warning" />
                <h2 className="mt-3 font-display text-2xl font-bold text-[#102A43] sm:text-3xl">
                  Your train is six hours late. What happens next?
                </h2>
                <p className="mt-2 max-w-2xl text-sm text-[#64748B]">
                  Instead of scrapping your entire vacation, Reroute AI repairs only the affected
                  Day 1 arrival window while keeping Days 2–5 and confirmed stays untouched.
                </p>
              </div>
              <SecondaryButton onClick={handleExploreDemo} isLoading={demoMutation.isPending}>
                Try Kerala demo live
              </SecondaryButton>
            </div>

            <div className="mt-8 grid gap-6 lg:grid-cols-2">
              <div className="rounded-2xl border border-slate-200 bg-white p-5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-[#64748B]">
                    Before Disruption
                  </span>
                  <StatusBadge label="Day 1 Morning" tone="neutral" />
                </div>
                <ul className="mt-4 space-y-3 text-sm">
                  <li className="flex items-center justify-between rounded-xl bg-slate-50 px-3.5 py-2.5">
                    <span className="font-medium text-[#102A43]">08:30 AM — Train arrives Ernakulam</span>
                    <span className="text-xs text-[#64748B]">Locked</span>
                  </li>
                  <li className="flex items-center justify-between rounded-xl border border-amber-200 bg-[#FFFBEB] px-3.5 py-2.5">
                    <span className="font-medium text-[#92400E]">10:00 AM — Fort Kochi Heritage Walk</span>
                    <span className="text-xs font-semibold text-[#92400E]">Conflict if delayed</span>
                  </li>
                  <li className="flex items-center justify-between rounded-xl bg-slate-50 px-3.5 py-2.5">
                    <span className="font-medium text-[#102A43]">Days 2–4 — Munnar, Alleppey, Varkala</span>
                    <span className="text-xs text-[#64748B]">Scheduled</span>
                  </li>
                </ul>
              </div>

              <div className="rounded-2xl border border-[#087F8C]/30 bg-white p-5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-[#087F8C]">
                    Proposed Recovery (Approval Required)
                  </span>
                  <StatusBadge label="Minimum-Change Plan" tone="success" />
                </div>
                <ul className="mt-4 space-y-3 text-sm">
                  <li className="flex items-center justify-between rounded-xl bg-amber-50 px-3.5 py-2.5">
                    <span className="flex items-center gap-2 font-medium text-[#92400E]">
                      <TrainFront className="h-4 w-4 shrink-0" aria-hidden="true" />
                      02:30 PM — Updated arrival (+6h delay)
                    </span>
                    <span className="text-xs text-[#92400E]">Arrival updated</span>
                  </li>
                  <li className="flex items-center justify-between rounded-xl border border-emerald-200 bg-[#ECFDF5] px-3.5 py-2.5">
                    <span className="font-medium text-[#065F46]">04:30 PM — Fort Kochi Walk (rescheduled)</span>
                    <span className="text-xs font-semibold text-[#065F46]">Preserved</span>
                  </li>
                  <li className="flex items-center justify-between rounded-xl bg-[#ECFDF5]/60 px-3.5 py-2.5">
                    <span className="font-medium text-[#065F46]">Days 2–4 — Munnar, Alleppey, Varkala</span>
                    <span className="text-xs font-semibold text-[#065F46]">100% Untouched</span>
                  </li>
                </ul>
              </div>
            </div>
          </div>
        </ResponsiveContainer>
      </section>

      {/* PRODUCT CAPABILITIES */}
      <section id="capabilities" className="border-t border-slate-200/80 bg-[#F8FAF9] py-12 sm:py-16">
        <ResponsiveContainer>
          <div className="grid items-center gap-10 lg:grid-cols-12">
            <div className="lg:col-span-5">
              <div className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm">
                <img
                  src="/images/kerala-munnar.jpg"
                  alt="Misty green tea plantations in Munnar, Kerala"
                  className="aspect-[4/3] w-full object-cover"
                />
                <div className="p-5">
                  <p className="font-display text-base font-bold text-[#102A43]">
                    Built for real-world travel constraints
                  </p>
                  <p className="mt-1 text-sm text-[#64748B]">
                    Every schedule change is validated against opening hours, estimated transit
                    durations, and your protected emergency reserve.
                  </p>
                </div>
              </div>
            </div>

            <div className="grid gap-5 sm:grid-cols-2 lg:col-span-7">
              {[
                {
                  title: "Personalized travel planning",
                  desc: "Schedules tailored to your dates, group size, pace, and interests.",
                  icon: <Compass className="h-5 w-5 text-[#087F8C]" aria-hidden="true" />,
                },
                {
                  title: "Dynamic disruption recovery",
                  desc: "Repairs delays, closures, and weather events with minimal changes.",
                  icon: <TrainFront className="h-5 w-5 text-[#087F8C]" aria-hidden="true" />,
                },
                {
                  title: "Budget intelligence",
                  desc: "Tracks committed costs, per-person shares, and discretionary spend.",
                  icon: <Wallet className="h-5 w-5 text-[#087F8C]" aria-hidden="true" />,
                },
                {
                  title: "What-if simulation",
                  desc: "Test hypothetical budget cuts or weather closures safely before committing.",
                  icon: <SlidersHorizontal className="h-5 w-5 text-[#087F8C]" aria-hidden="true" />,
                },
                {
                  title: "Conversational travel assistance",
                  desc: "Ask questions in plain English backed by deterministic trip tools.",
                  icon: <MessageSquareText className="h-5 w-5 text-[#087F8C]" aria-hidden="true" />,
                },
                {
                  title: "Explainable decisions",
                  desc: "Clear before-and-after diffs and approval controls for every update.",
                  icon: <ShieldCheck className="h-5 w-5 text-[#10B981]" aria-hidden="true" />,
                },
              ].map((cap) => (
                <div
                  key={cap.title}
                  className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs"
                >
                  <div className="mb-3 inline-flex rounded-xl bg-[#E6F4F5] p-2">{cap.icon}</div>
                  <h3 className="font-display text-base font-bold text-[#102A43]">{cap.title}</h3>
                  <p className="mt-1 text-sm text-[#64748B]">{cap.desc}</p>
                </div>
              ))}
            </div>
          </div>
        </ResponsiveContainer>
      </section>

      {/* MY TRIPS */}
      <MyTripsSection />

      {/* FINAL CALL TO ACTION */}
      <section className="border-t border-slate-200 bg-[#102A43] py-12 text-white">
        <ResponsiveContainer className="flex flex-col items-start justify-between gap-6 sm:flex-row sm:items-center">
          <div>
            <h2 className="font-display text-2xl font-bold sm:text-3xl">
              Ready to plan a trip that adapts?
            </h2>
            <p className="mt-2 max-w-xl text-sm text-slate-300">
              Create a custom itinerary in six quick steps or explore the 5-day Kerala demonstration.
            </p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Link href="/new">
              <PrimaryButton className="px-6 py-3">Plan my trip</PrimaryButton>
            </Link>
            <DarkOutlineButton
              onClick={handleExploreDemo}
              isLoading={demoMutation.isPending}
              className="px-6 py-3"
            >
              Explore Kerala demo
            </DarkOutlineButton>
          </div>
        </ResponsiveContainer>
      </section>
    </AppShell>
  );
}
