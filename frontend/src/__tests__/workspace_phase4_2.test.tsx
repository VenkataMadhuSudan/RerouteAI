import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { OptimizationPreviewPanel } from "@/components/workspace/OptimizationPreviewPanel";
import { BudgetAnalytics } from "@/components/workspace/BudgetAnalytics";
import { TripReadinessCard } from "@/components/workspace/TripReadinessCard";
import { AIAssistantDrawer } from "@/components/workspace/AIAssistantDrawer";
import { ItineraryTimeline } from "@/components/workspace/ItineraryTimeline";
import { apiClient, ApiError } from "@/lib/api";
import type { OptimizationResult, ScheduledActivity } from "@/lib/types";

function renderWithQuery(ui: React.ReactNode) {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const sampleActs: ScheduledActivity[] = [
  {
    activity_id: "a1",
    name: "Fort Kochi Walk",
    category: "culture",
    day_index: 0,
    start_min: 600,
    end_min: 720,
    duration_min: 120,
    travel_time_from_prev_min: 0,
    cost_total_minor: 0,
    currency: "INR",
    lat: 9.9658,
    lon: 76.2421,
    is_locked: false,
    is_outdoor: true,
    status: "scheduled",
    provenance: "curated",
  },
  {
    activity_id: "a2",
    name: "Munnar Tea Museum",
    category: "culture",
    day_index: 1,
    start_min: 540,
    end_min: 630,
    duration_min: 90,
    travel_time_from_prev_min: 180,
    cost_total_minor: 75000,
    currency: "INR",
    lat: 10.0956,
    lon: 77.0695,
    is_locked: false,
    is_outdoor: false,
    status: "scheduled",
    provenance: "curated",
  },
];

describe("Phase 4.2 Workspace Components", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.clear();
    Element.prototype.scrollIntoView = vi.fn();
  });

  it("renders optimization preview activities, handles activation and discard", () => {
    const onUse = vi.fn();
    const onRegen = vi.fn();
    const onDiscard = vi.fn();
    const onSelectAct = vi.fn();

    const optRes: OptimizationResult = {
      solver_status: "FEASIBLE",
      scheduled_activities: sampleActs,
      total_travel_time_min: 180,
      estimated_activity_cost_minor: 75000,
      projected_total_cost_minor: 75000,
      solver_runtime_ms: 420,
      validation_report: { is_valid: true, summary: "All 12 checks passed." },
      warnings: [],
      infeasibility_diagnostics: [],
      suggested_relaxations: [],
      proposal_id: "prop-init-1",
      provenance: "estimated",
    };

    renderWithQuery(
      <OptimizationPreviewPanel
        result={optRes}
        startDate="2027-02-10"
        durationDays={2}
        currency="INR"
        selectedDay="all"
        onSelectDay={vi.fn()}
        selectedActivityKey={null}
        onSelectActivity={onSelectAct}
        onUseItinerary={onUse}
        onRegenerate={onRegen}
        onDiscard={onDiscard}
        isActivating={false}
        isRegenerating={false}
      />,
    );

    expect(screen.getByText("Your suggested itinerary")).toBeInTheDocument();
    expect(screen.getByText("Schedule ready")).toBeInTheDocument();
    expect(screen.getByText("Fort Kochi Walk")).toBeInTheDocument();
    expect(screen.getByText("Munnar Tea Museum")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /use this itinerary/i }));
    expect(onUse).toHaveBeenCalledWith("prop-init-1");

    fireEvent.click(screen.getByRole("button", { name: /discard preview/i }));
    expect(onDiscard).toHaveBeenCalledTimes(1);
  });

  it("handles UNKNOWN solver status distinctly from impossible trips", () => {
    const unknownRes: OptimizationResult = {
      solver_status: "UNKNOWN",
      scheduled_activities: [],
      total_travel_time_min: 0,
      estimated_activity_cost_minor: 0,
      projected_total_cost_minor: 0,
      solver_runtime_ms: 5000,
      validation_report: { is_valid: false, summary: "Timeout" },
      warnings: [],
      infeasibility_diagnostics: ["Solver reached timeout before finding a feasible solution."],
      suggested_relaxations: [],
      provenance: "estimated",
    };

    renderWithQuery(
      <OptimizationPreviewPanel
        result={unknownRes}
        startDate="2027-02-10"
        durationDays={2}
        currency="INR"
        selectedDay="all"
        onSelectDay={vi.fn()}
        selectedActivityKey={null}
        onSelectActivity={vi.fn()}
        onUseItinerary={vi.fn()}
        onRegenerate={vi.fn()}
        onDiscard={vi.fn()}
        isActivating={false}
        isRegenerating={false}
      />,
    );

    expect(screen.getByText("Time limit reached")).toBeInTheDocument();
    expect(screen.getByText(/does not mean your trip is impossible/i)).toBeInTheDocument();
  });

  it("renders zero-expense warning in BudgetAnalytics and provisional TripReadinessCard", () => {
    renderWithQuery(
      <div>
        <BudgetAnalytics
          budget={{
            trip_id: "t1",
            currency: "INR",
            num_travellers: 2,
            total_budget_minor: 1000000,
            committed_costs_minor: 0,
            estimated_remaining_costs_minor: 0,
            actual_expenditure_minor: 0,
            projected_total_expenditure_minor: 0,
            emergency_reserve_minor: 0,
            protected_emergency_reserve_minor: 0,
            remaining_budget_minor: 1000000,
            discretionary_remaining_minor: 1000000,
            minimum_unavoidable_expenditure_minor: 0,
            constraint_shortfall_minor: 0,
            is_over_budget: false,
            over_budget_by_minor: 0,
            utilization_percentage: 0,
            per_person_projected_minor: 0,
            per_person_budget_minor: 500000,
            category_breakdown: [],
            daily_breakdown: [],
            accounting_notes: [],
          }}
          expenses={[]}
        />
        <TripReadinessCard
          health={{
            trip_id: "t1",
            overall_score: 52.5,
            assessment_status: "provisional",
            components: [
              {
                name: "budget_flexibility",
                weight: 0.25,
                raw_score: 50,
                weighted_contribution: 12.5,
                evaluated: false,
                observations: ["Provisional"],
              },
            ],
            supporting_observations: [],
            missing_information: ["No expenses recorded yet."],
            disclaimer: "Heuristic indicator only.",
            calculated_at: "2027-01-01T00:00:00Z",
          }}
        />
      </div>,
    );

    expect(screen.getByText("Incomplete expense estimates")).toBeInTheDocument();
    expect(screen.getByText("Provisional")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /view breakdown/i }));
    expect(screen.getByText(/No expenses recorded yet/i)).toBeInTheDocument();
  });

  it("handles AI first message, tool labels, proposal card, and 409 stale approval", async () => {
    const chatSpy = vi.spyOn(apiClient, "chatWithAgent").mockResolvedValue({
      response_id: "resp-1",
      conversation_id: "conv-1",
      request_id: "req-1",
      answer: "I prepared a revised itinerary for your 6-hour delay.",
      provider_used: "groq",
      model_used: "openai/gpt-oss-120b",
      ai_available: true,
      ai_status: "ok",
      tools_executed: [
        { tool_name: "recover_itinerary", duration_ms: 412, cached_hit: false, side_effect: "creates_pending_proposal" },
      ],
      evidence: {},
      provenance: ["simulated"],
      warnings: [],
      proposal_id: "prop-rec-1",
      requires_user_approval: true,
      active_state_modified: false,
      total_latency_ms: 950,
    });

    vi.spyOn(apiClient, "getProposal").mockResolvedValue({
      id: "prop-rec-1",
      trip_id: "trip-1",
      base_version_id: "v-1",
      trigger_type: "transport_delay",
      summary: "6h delay recovery",
      status: "pending",
      proposed_activities: sampleActs,
      comparison: {
        original_count: 2,
        revised_count: 2,
        activities_preserved: ["a2"],
        activities_rescheduled: [{ activity_id: "a1", name: "Fort Kochi Walk", from_day: 0, to_day: 0, from_start_min: 600, to_start_min: 930 }],
        activities_removed: [],
        activities_added: [],
        activities_replaced: [],
        original_budget_minor: 1000000,
        revised_budget_minor: 1000000,
        original_expenditure_minor: 75000,
        revised_expenditure_minor: 75000,
        expenditure_difference_minor: 0,
        original_travel_duration_min: 180,
        revised_travel_duration_min: 180,
        fixed_bookings_preserved: [],
        retention_percentage: 100,
        explanation: ["Retained 100% of activities."],
      },
      created_at: "2027-01-01T00:00:00Z",
    });

    const approveSpy = vi
      .spyOn(apiClient, "approveProposal")
      .mockRejectedValue(new ApiError(409, "VERSION_CONFLICT", "Stale proposal"));

    renderWithQuery(<AIAssistantDrawer tripId="trip-1" open={true} onClose={vi.fn()} />);

    const input = screen.getByLabelText("Message travel assistant");
    fireEvent.change(input, { target: { value: "Train delayed 6 hours" } });
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    await waitFor(() => {
      expect(chatSpy).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/I prepared a revised itinerary/i)).toBeInTheDocument();
      expect(screen.getByText(/How I checked this/i)).toBeInTheDocument();
      expect(screen.getByText("6h delay recovery")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /how i checked this/i }));
    expect(screen.getByText("Prepared a revised itinerary")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /approve changes/i }));
    fireEvent.click(screen.getByRole("button", { name: /approve & apply/i }));

    await waitFor(() => {
      expect(approveSpy).toHaveBeenCalledWith("trip-1", "prop-rec-1");
    });
  });

  it("renders consumer-friendly error with Retry and hides tool badges when AI fails with zero tools", async () => {
    const chatSpy = vi
      .spyOn(apiClient, "chatWithAgent")
      .mockResolvedValueOnce({
        response_id: "resp-fail",
        conversation_id: "conv-err",
        request_id: "req-err-1",
        answer: "Your travel assistant is temporarily unavailable. Please try again.",
        provider_used: "groq",
        ai_available: false,
        ai_status: "unavailable",
        tools_executed: [],
        evidence: {},
        provenance: ["curated"],
        warnings: ["Internal diagnostic"],
        proposal_id: null,
        requires_user_approval: false,
        active_state_modified: false,
        total_latency_ms: 300,
      })
      .mockResolvedValueOnce({
        response_id: "resp-ok",
        conversation_id: "conv-err",
        request_id: "req-err-2",
        answer: "You have ₹1,400 left.",
        provider_used: "groq",
        ai_available: true,
        ai_status: "ok",
        tools_executed: [{ tool_name: "get_budget", duration_ms: 210, cached_hit: false, side_effect: "read_only" }],
        evidence: {},
        provenance: ["estimated"],
        warnings: [],
        proposal_id: null,
        requires_user_approval: false,
        active_state_modified: false,
        total_latency_ms: 520,
      });

    renderWithQuery(<AIAssistantDrawer tripId="trip-err" open={true} onClose={vi.fn()} />);
    expect(screen.getByText("Your personal travel companion")).toBeInTheDocument();

    const input = screen.getByLabelText("Message travel assistant");
    fireEvent.change(input, { target: { value: "How much can we spend?" } });
    fireEvent.click(screen.getByRole("button", { name: /send message/i }));

    await waitFor(() => {
      expect(screen.getByText(/temporarily unavailable/i)).toBeInTheDocument();
      expect(screen.queryByText(/How I checked this/i)).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(chatSpy).toHaveBeenCalledTimes(2);
      expect(screen.getByText(/₹1,400 left/i)).toBeInTheDocument();
      expect(screen.getByText(/How I checked this/i)).toBeInTheDocument();
    });
  });

  it("renders departure transport on Day 5 when no activities are scheduled", () => {
    renderWithQuery(
      <ItineraryTimeline
        startDate="2027-02-10"
        durationDays={5}
        activities={sampleActs}
        currency="INR"
        selectedDay={4}
        onSelectDay={vi.fn()}
        selectedActivityKey={null}
        onSelectActivity={vi.fn()}
        transportationBookings={[
          {
            id: "tr-ret",
            trip_id: "trip-1",
            booking_type: "transport",
            title: "Sabari Express Return",
            origin: "Ernakulam",
            destination: "Hyderabad",
            start_at: "2027-02-14T18:30:00Z",
            end_at: "2027-02-15T14:00:00Z",
            cost_minor: 600000,
            currency: "INR",
            is_locked: true,
            status: "booked",
            delay_minutes: 0,
            provenance: "estimated",
          },
        ]}
      />,
    );

    expect(screen.getByText("Departure day")).toBeInTheDocument();
    expect(screen.getByText("Sabari Express Return")).toBeInTheDocument();
  });
});
