import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import { AppProviders } from "@/components/providers/QueryProvider";
import { TripCard } from "@/components/ui/TripComponents";
import { DestinationHeader } from "@/components/workspace/DestinationHeader";
import { BookingsPanel } from "@/components/workspace/BookingsPanel";
import { BackupAlternativesDrawer } from "@/components/workspace/BackupAlternativesDrawer";
import type { TripDigitalTwin, TripSummary } from "@/lib/types";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

function wrap(ui: React.ReactElement) {
  return <AppProviders>{ui}</AppProviders>;
}

const goaTrip: TripSummary = {
  id: "trip-goa-1",
  title: "Goa Coastal Escape",
  origin: "Hyderabad",
  destination: "Goa",
  start_date: "2027-03-10",
  end_date: "2027-03-12",
  duration_days: 3,
  num_travellers: 2,
  total_budget_minor: 2000000,
  currency: "INR",
  active_version_id: null,
  is_demo: false,
  provenance: "curated",
  created_at: "2027-01-02T10:00:00Z",
};

const keralaDemo: TripSummary = {
  ...goaTrip,
  id: "trip-kerala-demo",
  title: "Kerala 5-Day Group Escape (Demo)",
  destination: "Kerala",
  is_demo: true,
};

describe("Phase 5.2 multi-destination UI components", () => {
  it("renders neutral fallback instead of Kerala imagery for non-Kerala TripCard", () => {
    const { container } = render(wrap(<TripCard trip={goaTrip} />));
    expect(screen.getByLabelText("Goa destination placeholder")).toBeInTheDocument();
    expect(container.querySelector("img[src*='kerala']")).toBeNull();

    render(wrap(<TripCard trip={keralaDemo} />));
    expect(screen.getByAltText("Kerala travel cover")).toBeInTheDocument();
  });

  it("renders neutral header for non-Kerala DestinationHeader", () => {
    const twin = {
      trip: { ...goaTrip, updated_at: "2027-01-02T10:00:00Z" },
      preferences: {
        transport_preference: "flight",
        accommodation_tier: "mid",
        interests: ["beaches"],
        pace: "moderate",
      },
      transportation_bookings: [],
      accommodation_bookings: [],
      activity_bookings: [],
      scheduled_activities: [],
      planned_expenses: [],
      actual_expenses: [],
      all_expenses: [],
      budget_summary: {
        trip_id: goaTrip.id,
        currency: "INR",
        num_travellers: 2,
        total_budget_minor: 2000000,
        per_person_budget_minor: 1000000,
        committed_expenditure_minor: 0,
        estimated_expenditure_minor: 0,
        actual_expenditure_minor: 0,
        projected_total_expenditure_minor: 0,
        remaining_budget_minor: 2000000,
        protected_emergency_reserve_minor: 0,
        emergency_reserve_minor: 0,
        discretionary_remaining_minor: 2000000,
        utilization_percentage: 0,
        category_breakdown: [],
        daily_breakdown: [],
        warnings: [],
      },
      health_assessment: {
        trip_id: goaTrip.id,
        overall_score: 70,
        status_label: "Good",
        subscores: {
          budget_flexibility: 80,
          schedule_feasibility: 70,
          identified_risk_exposure: 80,
          availability_confidence: 60,
          backup_coverage: 60,
        },
        observations: [],
        limitations: [],
        methodology_note: "Heuristic",
      },
      disruptions: [],
      risk_assessments: [],
      decision_logs: [],
      provenance_summary: ["curated"],
    } as unknown as TripDigitalTwin;

    const { container } = render(wrap(<DestinationHeader twin={twin} />));
    expect(screen.getByLabelText("Goa destination header")).toBeInTheDocument();
    expect(container.querySelector("img[src*='kerala']")).toBeNull();
  });

  it("renders BookingsPanel with Add booking form toggle", () => {
    render(
      wrap(
        <BookingsPanel
          tripId="trip-goa-1"
          startDate="2027-03-10"
          currency="INR"
          transport={[]}
          accommodation={[]}
          activityBookings={[]}
          isDemo={false}
        />,
      ),
    );
    expect(screen.getByText(/Bookings & custom activities/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Add booking or activity/i }));
    expect(screen.getByText(/Save booking/i)).toBeInTheDocument();
  });

  it("renders BackupAlternativesDrawer with suggestions-only banner when open", () => {
    render(wrap(<BackupAlternativesDrawer tripId="trip-goa-1" open={true} onClose={vi.fn()} />));
    expect(screen.getByText(/Backup alternatives/i)).toBeInTheDocument();
    expect(screen.getByText(/Suggestions only:/i)).toBeInTheDocument();
  });
});
