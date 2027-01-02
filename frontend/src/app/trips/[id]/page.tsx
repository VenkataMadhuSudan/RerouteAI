"use client";

import React, { use, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRightLeft,
  Bot,
  CalendarDays,
  Compass,
  FlaskConical,
  History,
  Info,
  LayoutGrid,
  Map as MapIcon,
  Plus,
  ShieldCheck,
  Sparkles,
  TrainFront,
  Wallet,
  X,
} from "lucide-react";
import { apiClient, ApiError } from "@/lib/api";
import { formatMinorCurrency } from "@/lib/currency";
import type { ActivityDiscoveryResponse, DiscoveredActivityItem, OptimizationResult, ScheduledActivity } from "@/lib/types";
import { useToast } from "@/components/providers/QueryProvider";
import { BrandLogo } from "@/components/ui/BrandLogo";
import { PrimaryButton } from "@/components/ui/Buttons";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/States";
import { DestinationHeader } from "@/components/workspace/DestinationHeader";
import { ItineraryTimeline } from "@/components/workspace/ItineraryTimeline";
import { OptimizationPreviewPanel } from "@/components/workspace/OptimizationPreviewPanel";
import { BudgetAnalytics } from "@/components/workspace/BudgetAnalytics";
import { TripReadinessCard } from "@/components/workspace/TripReadinessCard";
import { WeatherStripCard } from "@/components/workspace/WeatherStripCard";
import { BookingsPanel } from "@/components/workspace/BookingsPanel";
import { AIAssistantDrawer } from "@/components/workspace/AIAssistantDrawer";
import { BackupAlternativesDrawer } from "@/components/workspace/BackupAlternativesDrawer";

const InteractiveMap = dynamic(() => import("@/components/workspace/InteractiveMap"), {
  ssr: false,
  loading: () => (
    <div className="h-[400px] w-full animate-pulse rounded-2xl border border-slate-200 bg-slate-100 lg:h-[520px]" />
  ),
});

type WorkspaceTab = "overview" | "itinerary" | "budget" | "bookings";

export default function TripWorkspacePage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id: tripId } = use(params);
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [activeTab, setActiveTab] = useState<WorkspaceTab>("overview");
  const [selectedDay, setSelectedDay] = useState<number | "all">("all");
  const [selectedActivityKey, setSelectedActivityKey] = useState<string | null>(null);
  const [mobileView, setMobileView] = useState<"timeline" | "map">("timeline");
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [backupsOpen, setBackupsOpen] = useState(false);
  const [discoverOpen, setDiscoverOpen] = useState(false);
  const [discoveredData, setDiscoveredData] = useState<ActivityDiscoveryResponse | null>(null);
  const [previewResult, setPreviewResult] = useState<OptimizationResult | null>(null);

  const discoverMutation = useMutation({
    mutationFn: () =>
      apiClient.discoverActivities({
        destination: twin?.trip.destination || "",
        interests: twin?.preferences?.interests || [],
        limit: 15,
      }),
    onSuccess: (res) => {
      setDiscoveredData(res);
      setDiscoverOpen(true);
    },
    onError: (err) => {
      pushToast({
        variant: "error",
        title: "Activity discovery failed",
        description: err instanceof ApiError ? err.message : "Could not discover activities.",
      });
    },
  });

  const addDiscoveredMutation = useMutation({
    mutationFn: (item: DiscoveredActivityItem) => {
      if (!twin) throw new Error("Trip not loaded");
      const dt = new Date(`${twin.trip.start_date}T09:00:00Z`);
      const endDt = new Date(dt.getTime() + item.duration_min * 60_000);
      return apiClient.createBooking(tripId, {
        booking_type: "activity",
        title: item.name,
        destination: item.area || twin.trip.destination,
        start_at: dt.toISOString(),
        end_at: endDt.toISOString(),
        lat: item.lat ?? null,
        lon: item.lon ?? null,
        cost_minor: item.cost_per_person_minor * twin.trip.num_travellers,
        currency: twin.trip.currency,
        is_locked: false,
        status: "planned",
        payment_status: "unpaid",
        category: item.category,
        duration_min: item.duration_min,
        is_outdoor: item.is_outdoor,
      });
    },
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ["digital-twin", tripId] });
      pushToast({
        variant: "success",
        title: "Activity added to trip",
        description: `${res.booking.title} is now available for itinerary generation.`,
      });
    },
    onError: (err) => {
      pushToast({
        variant: "error",
        title: "Could not add activity",
        description: err instanceof ApiError ? err.message : "Please try again.",
      });
    },
  });

  const {
    data: twin,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["digital-twin", tripId],
    queryFn: ({ signal }) => apiClient.getDigitalTwin(tripId, signal),
  });

  const { data: weather } = useQuery({
    queryKey: ["trip-weather", tripId],
    queryFn: ({ signal }) => apiClient.getTripWeather(tripId, signal),
    enabled: Boolean(twin),
    retry: 1,
  });

  const { data: routePlans = [] } = useQuery({
    queryKey: ["trip-routes", tripId],
    queryFn: ({ signal }) => apiClient.getTripRoutes(tripId, signal),
    enabled: Boolean(twin),
    retry: 1,
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      apiClient.optimizePreview(tripId, twin?.preferences?.pace || "moderate", true),
    onSuccess: (res) => {
      setPreviewResult(res);
      setSelectedDay("all");
      setSelectedActivityKey(null);
    },
    onError: (err) => {
      pushToast({
        variant: "error",
        title: "Could not generate itinerary",
        description: err instanceof ApiError ? err.message : "Please try again.",
      });
    },
  });

  const activateMutation = useMutation({
    mutationFn: (proposalId: string) => apiClient.approveProposal(tripId, proposalId),
    onSuccess: (ver) => {
      setPreviewResult(null);
      setSelectedActivityKey(null);
      queryClient.invalidateQueries({ queryKey: ["digital-twin", tripId] });
      queryClient.invalidateQueries({ queryKey: ["trips"] });
      pushToast({
        variant: "success",
        title: "Itinerary saved",
        description: `Version v${ver.version_number} is now your active trip plan.`,
      });
    },
    onError: (err) => {
      const msg =
        err instanceof ApiError && err.status === 409
          ? "Your trip changed since this preview was generated. Please regenerate."
          : err instanceof ApiError
          ? err.message
          : "Could not activate itinerary.";
      pushToast({ variant: "error", title: "Activation failed", description: msg });
    },
  });

  const handleSelectActivity = (_act: ScheduledActivity, key: string) => {
    setSelectedActivityKey(key);
  };

  const displayedActivities = previewResult?.scheduled_activities?.length
    ? previewResult.scheduled_activities
    : twin?.scheduled_activities || [];

  return (
    <div className="flex min-h-screen flex-col bg-[#F8FAF9] text-[#102A43]">
      {/* WORKSPACE TOP BAR */}
      <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur-sm">
        <div className="mx-auto flex h-16 w-full max-w-[1440px] items-center justify-between gap-4 px-4 sm:px-6">
          <div className="flex items-center gap-4">
            <BrandLogo />
            <span className="hidden h-5 w-px bg-slate-200 sm:inline-block" />
            <Link
              href="/#my-trips"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#64748B] hover:text-[#102A43] sm:text-sm"
            >
              <ArrowLeft className="h-4 w-4" aria-hidden="true" />
              My trips
            </Link>
          </div>

          <button
            type="button"
            onClick={() => setAssistantOpen((o) => !o)}
            className="inline-flex items-center gap-2 rounded-xl bg-[#087F8C] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#066670] sm:text-sm"
          >
            <Bot className="h-4 w-4" aria-hidden="true" />
            <span>{assistantOpen ? "Close Assistant" : "AI Assistant"}</span>
          </button>
        </div>
      </header>

      <div className="mx-auto flex w-full max-w-[1440px] flex-1 gap-6 px-4 py-5 sm:px-6 lg:py-6">
        <main className="min-w-0 flex-1 space-y-5">
          {isLoading && <LoadingSkeleton rows={4} />}

          {isError && (
            <ErrorState
              title="Unable to load trip workspace"
              message={
                error instanceof ApiError
                  ? error.message
                  : "Could not retrieve trip details from the backend."
              }
              onRetry={() => refetch()}
            />
          )}

          {!isLoading && !isError && twin && (
            <>
              <DestinationHeader twin={twin} />

              {twin.data_availability_notice && (
                <div className="flex items-start gap-3 rounded-2xl border border-amber-200 bg-[#FFFBEB] p-4 text-sm text-[#92400E]">
                  <Info className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                  <div>
                    <p className="font-semibold">Limited destination coverage</p>
                    <p className="mt-0.5">{twin.data_availability_notice}</p>
                  </div>
                </div>
              )}

              {/* WORKSPACE TABS + FLAGSHIP ACTIONS */}
              <nav
                aria-label="Trip workspace sections"
                className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 pb-3"
              >
                <div className="flex flex-wrap gap-2">
                  {[
                    { id: "overview" as const, label: "Overview", icon: <LayoutGrid className="h-4 w-4" /> },
                    { id: "itinerary" as const, label: "Itinerary & Map", icon: <CalendarDays className="h-4 w-4" /> },
                    { id: "budget" as const, label: "Budget", icon: <Wallet className="h-4 w-4" /> },
                    { id: "bookings" as const, label: "Bookings", icon: <TrainFront className="h-4 w-4" /> },
                  ].map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => setActiveTab(tab.id)}
                      className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold transition-colors ${
                        activeTab === tab.id
                          ? "bg-[#102A43] text-white"
                          : "bg-white text-[#64748B] hover:bg-slate-100 hover:text-[#102A43]"
                      }`}
                    >
                      {tab.icon}
                      {tab.label}
                    </button>
                  ))}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => discoverMutation.mutate()}
                    disabled={discoverMutation.isPending}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-[#102A43] transition-colors hover:bg-slate-100 sm:text-sm"
                  >
                    <Compass className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
                    {discoverMutation.isPending ? "Discovering..." : "Discover activities"}
                  </button>
                  <button
                    type="button"
                    onClick={() => setBackupsOpen(true)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-[#102A43] transition-colors hover:bg-slate-100 sm:text-sm"
                  >
                    <ArrowRightLeft className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
                    Backup options
                  </button>
                  <Link
                    href={`/trips/${twin.trip.id}/simulate`}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[#087F8C]/40 bg-[#E6F4F5]/60 px-3.5 py-2 text-xs font-semibold text-[#087F8C] transition-colors hover:bg-[#087F8C] hover:text-white sm:text-sm"
                  >
                    <FlaskConical className="h-4 w-4" aria-hidden="true" />
                    What-if Lab
                  </Link>
                  <Link
                    href={`/trips/${twin.trip.id}/decisions`}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-[#102A43] transition-colors hover:bg-slate-100 sm:text-sm"
                  >
                    <History className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
                    Decisions
                  </Link>
                </div>
              </nav>

              {discoverOpen && discoveredData && (
                <div className="rounded-2xl border border-[#087F8C]/30 bg-white p-5 shadow-xs space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <div>
                      <h2 className="font-display text-base font-bold text-[#102A43]">
                        Discovered activities for {discoveredData.destination} ({discoveredData.activities.length})
                      </h2>
                      <p className="text-xs text-[#64748B]">
                        Source: {discoveredData.data_source.replace(/_/g, " ")}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setDiscoverOpen(false)}
                      aria-label="Close discovered activities"
                      className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                  {discoveredData.limitations.length > 0 && (
                    <p className="rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-900">
                      {discoveredData.limitations.join(" ")}
                    </p>
                  )}
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {discoveredData.activities.slice(0, 9).map((act) => (
                      <div
                        key={act.activity_id}
                        className="flex flex-col justify-between rounded-xl border border-slate-200 bg-[#F8FAF9] p-3 text-xs"
                      >
                        <div>
                          <div className="flex items-start justify-between gap-2">
                            <span className="font-semibold text-[#102A43]">{act.name}</span>
                            <span className="shrink-0 rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-[#64748B] border border-slate-200">
                              {act.cost_status === "unknown_cost"
                                ? "Cost unverified"
                                : act.cost_status === "verified_free"
                                  ? "Free"
                                  : formatMinorCurrency(act.cost_per_person_minor, act.currency)}
                            </span>
                          </div>
                          <p className="mt-1 text-[11px] text-[#64748B]">
                            {act.category} • {act.duration_min}m • {act.is_outdoor ? "Outdoor" : "Indoor"}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => addDiscoveredMutation.mutate(act)}
                          disabled={addDiscoveredMutation.isPending}
                          className="mt-2.5 inline-flex items-center justify-center gap-1 rounded-lg bg-[#087F8C] px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-[#066670]"
                        >
                          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                          Add to trip
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* FINANCIAL SUMMARY ROW (Overview & Budget) */}
              {(activeTab === "overview" || activeTab === "budget") && (
                <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
                  {[
                    {
                      label: "Total group budget",
                      value: formatMinorCurrency(
                        twin.budget_summary.total_budget_minor,
                        twin.budget_summary.currency,
                      ),
                      sub: `${formatMinorCurrency(
                        twin.budget_summary.per_person_budget_minor,
                        twin.budget_summary.currency,
                      )} / person`,
                      icon: <Wallet className="h-4 w-4 text-[#087F8C]" />,
                    },
                    {
                      label: "Estimated expenses",
                      value: formatMinorCurrency(
                        twin.budget_summary.projected_total_expenditure_minor,
                        twin.budget_summary.currency,
                      ),
                      sub: `${twin.budget_summary.utilization_percentage}% of budget`,
                      icon: <Wallet className="h-4 w-4 text-[#102A43]" />,
                    },
                    {
                      label: "Emergency reserve",
                      value: formatMinorCurrency(
                        twin.budget_summary.protected_emergency_reserve_minor,
                        twin.budget_summary.currency,
                      ),
                      sub: "Protected safety buffer",
                      icon: <ShieldCheck className="h-4 w-4 text-[#10B981]" />,
                    },
                    {
                      label: "Available to spend",
                      value: formatMinorCurrency(
                        twin.budget_summary.discretionary_remaining_minor,
                        twin.budget_summary.currency,
                      ),
                      sub:
                        twin.budget_summary.discretionary_remaining_minor < 0
                          ? "Exceeds discretionary limit"
                          : "After protected reserve",
                      icon: <Sparkles className="h-4 w-4 text-[#087F8C]" />,
                    },
                  ].map((card) => (
                    <div
                      key={card.label}
                      className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs sm:p-5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-[#64748B]">{card.label}</span>
                        {card.icon}
                      </div>
                      <p className="mt-1.5 font-display text-lg font-bold text-[#102A43] sm:text-2xl">
                        {card.value}
                      </p>
                      <p className="mt-0.5 text-[11px] text-[#64748B] sm:text-xs">{card.sub}</p>
                    </div>
                  ))}
                </div>
              )}

              {/* OVERVIEW READINESS & WEATHER */}
              {activeTab === "overview" && (
                <div className="space-y-4">
                  <TripReadinessCard health={twin.health_assessment} />
                  <WeatherStripCard weather={weather} tripId={twin.trip.id} />
                </div>
              )}

              {/* ITINERARY & MAP SECTION */}
              {(activeTab === "overview" || activeTab === "itinerary") && (
                <div className="space-y-5">
                  {previewResult ? (
                    <div className="grid gap-6 lg:grid-cols-12">
                      <div className="lg:col-span-7">
                        <OptimizationPreviewPanel
                          result={previewResult}
                          startDate={twin.trip.start_date}
                          durationDays={twin.trip.duration_days}
                          currency={twin.trip.currency}
                          selectedDay={selectedDay}
                          onSelectDay={setSelectedDay}
                          selectedActivityKey={selectedActivityKey}
                          onSelectActivity={handleSelectActivity}
                          onUseItinerary={(pid) => activateMutation.mutate(pid)}
                          onRegenerate={() => generateMutation.mutate()}
                          onDiscard={() => setPreviewResult(null)}
                          isActivating={activateMutation.isPending}
                          isRegenerating={generateMutation.isPending}
                        />
                      </div>
                      <div className="lg:col-span-5">
                        <div className="lg:sticky lg:top-20">
                          <InteractiveMap
                            activities={displayedActivities}
                            stays={twin.accommodation_bookings}
                            selectedDay={selectedDay}
                            selectedActivityKey={selectedActivityKey}
                            onSelectActivity={handleSelectActivity}
                            isPreview
                          />
                        </div>
                      </div>
                    </div>
                  ) : twin.scheduled_activities.length === 0 ? (
                    <EmptyState
                      title="No scheduled activities yet"
                      description={
                        twin.data_availability_notice
                          ? "This destination does not have curated activities in our local catalog yet."
                          : "Generate a personalized day-by-day itinerary tailored to your dates, budget, and pace."
                      }
                      action={
                        !twin.data_availability_notice ? (
                          <PrimaryButton
                            onClick={() => generateMutation.mutate()}
                            isLoading={generateMutation.isPending}
                          >
                            <Sparkles className="h-4 w-4" aria-hidden="true" />
                            Generate itinerary
                          </PrimaryButton>
                        ) : undefined
                      }
                    />
                  ) : (
                    <>
                      {/* MOBILE VIEW SWITCHER */}
                      <div className="flex gap-2 lg:hidden">
                        <button
                          type="button"
                          onClick={() => setMobileView("timeline")}
                          className={`flex-1 rounded-xl py-2 text-xs font-semibold ${
                            mobileView === "timeline"
                              ? "bg-[#102A43] text-white"
                              : "border border-slate-200 bg-white text-[#64748B]"
                          }`}
                        >
                          Timeline
                        </button>
                        <button
                          type="button"
                          onClick={() => setMobileView("map")}
                          className={`inline-flex flex-1 items-center justify-center gap-1.5 rounded-xl py-2 text-xs font-semibold ${
                            mobileView === "map"
                              ? "bg-[#087F8C] text-white"
                              : "border border-slate-200 bg-white text-[#64748B]"
                          }`}
                        >
                          <MapIcon className="h-3.5 w-3.5" aria-hidden="true" />
                          Map
                        </button>
                      </div>

                      <div className="grid gap-6 lg:grid-cols-12">
                        <div
                          className={`${
                            mobileView === "timeline" ? "block" : "hidden"
                          } lg:col-span-7 lg:block`}
                        >
                          <ItineraryTimeline
                            startDate={twin.trip.start_date}
                            durationDays={twin.trip.duration_days}
                            activities={twin.scheduled_activities}
                            currency={twin.trip.currency}
                            selectedDay={selectedDay}
                            onSelectDay={setSelectedDay}
                            selectedActivityKey={selectedActivityKey}
                            onSelectActivity={handleSelectActivity}
                            transportationBookings={twin.transportation_bookings}
                          />
                        </div>
                        <div
                          className={`${
                            mobileView === "map" ? "block" : "hidden"
                          } lg:col-span-5 lg:block`}
                        >
                          <div className="lg:sticky lg:top-20">
                            <InteractiveMap
                              activities={twin.scheduled_activities}
                              stays={twin.accommodation_bookings}
                              selectedDay={selectedDay}
                              selectedActivityKey={selectedActivityKey}
                              onSelectActivity={handleSelectActivity}
                              routePlans={routePlans}
                            />
                          </div>
                        </div>
                      </div>
                    </>
                  )}
                </div>
              )}

              {/* BUDGET ANALYTICS TAB */}
              {activeTab === "budget" && (
                <BudgetAnalytics
                  budget={twin.budget_summary}
                  expenses={twin.all_expenses || []}
                />
              )}

              {/* BOOKINGS TAB */}
              {activeTab === "bookings" && (
                <BookingsPanel
                  tripId={twin.trip.id}
                  startDate={twin.trip.start_date}
                  currency={twin.trip.currency}
                  transport={twin.transportation_bookings}
                  accommodation={twin.accommodation_bookings}
                  activityBookings={twin.activity_bookings || []}
                  isDemo={twin.trip.is_demo}
                />
              )}
            </>
          )}
        </main>

        {/* PERSISTENT AI ASSISTANT & BACKUP DRAWERS */}
        {twin && (
          <>
            <AIAssistantDrawer
              tripId={twin.trip.id}
              open={assistantOpen}
              onClose={() => setAssistantOpen(false)}
            />
            <BackupAlternativesDrawer
              tripId={twin.trip.id}
              open={backupsOpen}
              onClose={() => setBackupsOpen(false)}
            />
          </>
        )}
      </div>
    </div>
  );
}
