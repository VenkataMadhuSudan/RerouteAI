import React from "react";
import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { ScenarioSelector } from "@/components/disruption/ScenarioSelector";
import { ItineraryComparisonView } from "@/components/disruption/ItineraryComparisonView";
import { InfeasibilityPanel } from "@/components/disruption/InfeasibilityPanel";
import type { ItineraryComparisonDiff, ScheduledActivity, TripDigitalTwin } from "@/lib/types";

const mockTwin: TripDigitalTwin = {
  trip: {
    id: "trip-demo",
    title: "Kerala 5-Day Group Escape",
    origin: "Hyderabad",
    destination: "Kerala",
    start_date: "2027-02-10",
    end_date: "2027-02-14",
    duration_days: 5,
    num_travellers: 5,
    total_budget_minor: 3750000,
    currency: "INR",
    active_version_id: "ver-1",
    is_demo: true,
    provenance: "curated",
    created_at: "2027-01-01T00:00:00Z",
    updated_at: "2027-01-01T00:00:00Z",
    preferences: {
      transport_preference: "train",
      accommodation_tier: "budget",
      interests: ["nature", "beaches"],
      pace: "moderate",
    },
    data_availability_notice: null,
  },
  preferences: {
    transport_preference: "train",
    accommodation_tier: "budget",
    interests: ["nature", "beaches"],
    pace: "moderate",
  },
  transportation_bookings: [
    {
      id: "tr-1",
      trip_id: "trip-demo",
      booking_type: "transport",
      title: "Sabari Express",
      origin: "Hyderabad",
      destination: "Ernakulam",
      start_at: "2027-02-09T12:20:00Z",
      end_at: "2027-02-10T08:30:00Z",
      cost_minor: 600000,
      currency: "INR",
      is_locked: true,
      status: "booked",
      delay_minutes: 0,
      provenance: "estimated",
    },
  ],
  accommodation_bookings: [],
  activity_bookings: [],
  active_version: null,
  all_expenses: [],
  scheduled_activities: [
    {
      activity_id: "act-1",
      name: "Munnar Tea Trail",
      category: "Nature",
      day_index: 1,
      start_min: 540,
      end_min: 720,
      duration_min: 180,
      travel_time_from_prev_min: 0,
      cost_total_minor: 100000,
      currency: "INR",
      status: "scheduled",
      is_locked: false,
      is_outdoor: true,
      lat: 10.08,
      lon: 77.05,
      provenance: "curated",
    },
  ],
  budget_summary: {
    trip_id: "trip-demo",
    num_travellers: 5,
    total_budget_minor: 3750000,
    currency: "INR",
    committed_costs_minor: 2200000,
    estimated_remaining_costs_minor: 1160000,
    actual_expenditure_minor: 0,
    projected_total_expenditure_minor: 3360000,
    remaining_budget_minor: 390000,
    emergency_reserve_minor: 250000,
    protected_emergency_reserve_minor: 250000,
    discretionary_remaining_minor: 140000,
    minimum_unavoidable_expenditure_minor: 3200000,
    constraint_shortfall_minor: 0,
    utilization_percentage: 89.6,
    is_over_budget: false,
    over_budget_by_minor: 0,
    per_person_budget_minor: 750000,
    per_person_projected_minor: 672000,
    category_breakdown: [],
    daily_breakdown: [],
    accounting_notes: [],
  },
  health_assessment: {
    trip_id: "trip-demo",
    overall_score: 88,
    assessment_status: "complete",
    components: [],
    supporting_observations: [],
    missing_information: [],
    disclaimer: "Heuristic",
    calculated_at: "2027-01-01T00:00:00Z",
  },
  provenance_summary: ["curated"],
  data_availability_notice: null,
  reconstructed_at: "2027-01-01T00:00:00Z",
};

describe("Phase 4.3 Disruption Centre & Comparison Components", () => {
  it("renders all 8 scenarios, does not fire on slider move, and executes budget preset", () => {
    const onRun = vi.fn();
    render(<ScenarioSelector twin={mockTwin} onRunSimulation={onRun} isSimulating={false} />);

    expect(screen.getAllByRole("tab")).toHaveLength(8);
    const slider = screen.getByLabelText("Delay minutes exact input");
    fireEvent.change(slider, { target: { value: "240" } });
    expect(onRun).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: /budget cut by ₹5,000/i }));
    expect(onRun).toHaveBeenCalledWith(
      expect.objectContaining({
        disruption_type: "budget_reduction",
        new_budget_minor: 3250000,
      }),
    );
  });

  it("renders semantic comparison badges, changed-only filter, and technical details", () => {
    const orig: ScheduledActivity[] = [
      { ...mockTwin.scheduled_activities[0], activity_id: "a1", name: "Fort Kochi" },
      { ...mockTwin.scheduled_activities[0], activity_id: "a2", name: "Munnar Trail" },
    ];
    const rev: ScheduledActivity[] = [
      { ...mockTwin.scheduled_activities[0], activity_id: "a1", name: "Fort Kochi" },
      { ...mockTwin.scheduled_activities[0], activity_id: "a2", name: "Munnar Trail", start_min: 600, end_min: 780 },
    ];
    const diff: ItineraryComparisonDiff = {
      original_count: 2,
      revised_count: 2,
      activities_preserved: ["a1"],
      activities_rescheduled: [
        {
          activity_id: "a2",
          name: "Munnar Trail",
          from_day: 1,
          to_day: 1,
          from_start_min: 540,
          to_start_min: 600,
        },
      ],
      activities_removed: [],
      activities_added: [],
      activities_replaced: [],
      original_budget_minor: 3750000,
      revised_budget_minor: 3750000,
      original_expenditure_minor: 3360000,
      revised_expenditure_minor: 3360000,
      expenditure_difference_minor: 0,
      original_travel_duration_min: 120,
      revised_travel_duration_min: 135,
      fixed_bookings_preserved: ["tr-1"],
      retention_percentage: 100,
      explanation: ["Rescheduled Munnar Trail by 60 minutes."],
    };

    render(
      <ItineraryComparisonView
        comparison={diff}
        originalActivities={orig}
        revisedActivities={rev}
        startDate="2027-02-10"
        emergencyReserveMinor={250000}
        solverStatus="OPTIMAL"
        solverRuntimeMs={42}
      />,
    );

    expect(screen.getByText(/Preserved: 1/i)).toBeInTheDocument();
    expect(screen.getByText(/Rescheduled: 1/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /show changed only/i }));
    expect(screen.queryByText("Fort Kochi")).not.toBeInTheDocument();
    expect(screen.getAllByText("Munnar Trail").length).toBeGreaterThanOrEqual(1);

    fireEvent.click(screen.getByRole("button", { name: /technical details/i }));
    expect(screen.getByText(/Solver: OPTIMAL/i)).toBeInTheDocument();
  });

  it("renders INFEASIBLE budget diagnostics and UNKNOWN timeout retry action", () => {
    const onRetry = vi.fn();
    const { rerender } = render(
      <InfeasibilityPanel
        solverStatus="INFEASIBLE"
        diagnostics={["Requested budget is below minimum protected commitments."]}
        relaxations={["Increase budget by ₹2,000"]}
        budgetDiagnostics={{
          requested_budget_minor: 3250000,
          current_projected_expenditure_minor: 3360000,
          projected_shortfall_minor: 110000,
          fixed_commitments_minor: 3200000,
          protected_emergency_reserve_minor: 250000,
          minimum_protected_funding_minor: 3450000,
          minimum_funding_shortfall_minor: 200000,
          is_proven_minimum: false,
          currency: "INR",
        }}
      />,
    );

    expect(screen.getByText(/No feasible itinerary under current constraints/i)).toBeInTheDocument();
    expect(screen.getByText(/₹34,500/)).toBeInTheDocument();
    expect(screen.getAllByText(/₹2,000/).length).toBeGreaterThanOrEqual(1);

    rerender(
      <InfeasibilityPanel
        solverStatus="UNKNOWN"
        diagnostics={[]}
        relaxations={[]}
        onRetryLongerTimeout={onRetry}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /retry with 12s timeout/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});
