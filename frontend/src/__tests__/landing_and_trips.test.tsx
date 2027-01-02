import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import LandingPage from "@/app/page";
import { MyTripsSection } from "@/components/landing/MyTripsSection";
import { apiClient, ApiError } from "@/lib/api";

const pushMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

function renderWithQuery(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("LandingPage and MyTripsSection", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders error state with retry and retrieves trips on retry", async () => {
    const listSpy = vi
      .spyOn(apiClient, "listTrips")
      .mockRejectedValueOnce(new ApiError(0, "NETWORK_ERROR", "Backend offline"))
      .mockResolvedValueOnce([
        {
          id: "t-1",
          title: "Kerala 5-Day Group Escape (Demo)",
          origin: "Hyderabad",
          destination: "Kerala",
          start_date: "2027-02-10",
          end_date: "2027-02-14",
          duration_days: 5,
          num_travellers: 5,
          total_budget_minor: 3750000,
          currency: "INR",
          active_version_id: "v-1",
          is_demo: true,
          provenance: "curated",
          created_at: "2027-01-01T00:00:00Z",
        },
      ]);

    renderWithQuery(<MyTripsSection />);

    await waitFor(() => {
      expect(screen.getByText("Backend offline")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /retry/i }));

    await waitFor(() => {
      expect(screen.getByText("Kerala 5-Day Group Escape (Demo)")).toBeInTheDocument();
      expect(listSpy).toHaveBeenCalledTimes(2);
    });
  });

  it("navigates to Kerala demo workspace without reset=true", async () => {
    vi.spyOn(apiClient, "listTrips").mockResolvedValue([]);
    const demoSpy = vi.spyOn(apiClient, "loadKeralaDemo").mockResolvedValue({
      trip: {
        id: "demo-uuid-1",
        title: "Kerala 5-Day Group Escape (Demo)",
        origin: "Hyderabad",
        destination: "Kerala",
        start_date: "2027-02-10",
        end_date: "2027-02-14",
        duration_days: 5,
        num_travellers: 5,
        total_budget_minor: 3750000,
        currency: "INR",
        active_version_id: "v-1",
        is_demo: true,
        provenance: "curated",
        created_at: "2027-01-01T00:00:00Z",
        updated_at: "2027-01-01T00:00:00Z",
        preferences: null,
        data_availability_notice: null,
      },
      preferences: null,
      transportation_bookings: [],
      accommodation_bookings: [],
      activity_bookings: [],
      active_version: null,
      scheduled_activities: [],
      all_expenses: [],
      budget_summary: {} as never,
      health_assessment: {} as never,
      provenance_summary: [],
      data_availability_notice: null,
      reconstructed_at: "2027-01-01T00:00:00Z",
    });

    renderWithQuery(<LandingPage />);

    const demoBtns = screen.getAllByRole("button", { name: /explore kerala demo/i });
    fireEvent.click(demoBtns[0]);

    await waitFor(() => {
      expect(demoSpy).toHaveBeenCalledTimes(1);
      expect(pushMock).toHaveBeenCalledWith("/trips/demo-uuid-1");
    });
  });

  it("supports three-dot Rename and Delete with confirmation while protecting demo trip", async () => {
    vi.spyOn(apiClient, "listTrips").mockResolvedValue([
      {
        id: "demo-1",
        title: "Kerala 5-Day Group Escape (Demo)",
        origin: "Hyderabad",
        destination: "Kerala",
        start_date: "2027-02-10",
        end_date: "2027-02-14",
        duration_days: 5,
        num_travellers: 5,
        total_budget_minor: 3750000,
        currency: "INR",
        active_version_id: "v-1",
        is_demo: true,
        provenance: "curated",
        created_at: "2027-01-01T00:00:00Z",
      },
      {
        id: "user-1",
        title: "Something",
        origin: "Hyderabad",
        destination: "Kerala",
        start_date: "2027-02-10",
        end_date: "2027-02-14",
        duration_days: 5,
        num_travellers: 5,
        total_budget_minor: 4000000,
        currency: "INR",
        active_version_id: null,
        is_demo: false,
        provenance: "curated",
        created_at: "2027-01-01T00:00:00Z",
      },
    ]);
    const renameSpy = vi.spyOn(apiClient, "renameTrip").mockResolvedValue({} as never);
    const deleteSpy = vi.spyOn(apiClient, "deleteTrip").mockResolvedValue({ deleted: true, trip_id: "user-1" });

    renderWithQuery(<MyTripsSection />);
    await waitFor(() => expect(screen.getByText("Something")).toBeInTheDocument());

    // Demo trip delete is protected
    fireEvent.click(screen.getByRole("button", { name: "Trip actions for Kerala 5-Day Group Escape (Demo)" }));
    const demoDelete = screen.getByRole("menuitem", { name: /delete \(demo protected\)/i });
    expect(demoDelete).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Trip actions for Kerala 5-Day Group Escape (Demo)" }));

    // User trip Rename
    fireEvent.click(screen.getByRole("button", { name: "Trip actions for Something" }));
    fireEvent.click(screen.getByRole("menuitem", { name: /rename trip/i }));
    fireEvent.change(screen.getByLabelText("New trip name"), { target: { value: "Munnar Family Trip" } });
    fireEvent.click(screen.getByRole("button", { name: /save name/i }));
    await waitFor(() => expect(renameSpy).toHaveBeenCalledWith("user-1", "Munnar Family Trip"));

    // User trip Delete with confirmation
    fireEvent.click(screen.getByRole("button", { name: "Trip actions for Something" }));
    fireEvent.click(screen.getByRole("menuitem", { name: /^delete trip$/i }));
    expect(screen.getByText(/permanently delete "Something"/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete trip" }));
    await waitFor(() => expect(deleteSpy).toHaveBeenCalledWith("user-1"));
  });
});
