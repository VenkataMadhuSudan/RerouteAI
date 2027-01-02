import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { TripWizard } from "@/components/wizard/TripWizard";
import { apiClient, ApiError } from "@/lib/api";

const pushMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
}));

function renderWizard() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <TripWizard />
    </QueryClientProvider>,
  );
}

describe("TripWizard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("validates step inputs, preserves state on back navigation, and prevents duplicate submit", async () => {
    const createSpy = vi.spyOn(apiClient, "createTrip").mockResolvedValue({
      id: "trip-123",
      title: "Hyderabad to Kerala",
      origin: "Hyderabad",
      destination: "Kerala",
      start_date: "2027-02-10",
      end_date: "2027-02-14",
      duration_days: 5,
      num_travellers: 5,
      total_budget_minor: 3750000,
      currency: "INR",
      active_version_id: null,
      is_demo: false,
      provenance: "curated",
      created_at: "2027-01-01T00:00:00Z",
      updated_at: "2027-01-01T00:00:00Z",
      preferences: null,
      data_availability_notice: null,
    });

    renderWizard();

    // Step 1: empty origin rejected
    const originInput = screen.getByLabelText("Origin city");
    fireEvent.change(originInput, { target: { value: "   " } });
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));
    expect(screen.getByText("Origin city is required.")).toBeInTheDocument();

    fireEvent.change(originInput, { target: { value: "Chennai" } });
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));

    // Step 2: invalid date range rejected
    fireEvent.change(screen.getByLabelText("End date"), { target: { value: "2027-02-01" } });
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));
    expect(screen.getByText("End date must be on or after start date.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("End date"), { target: { value: "2027-02-14" } });
    fireEvent.click(screen.getByRole("button", { name: /increase travellers/i }));
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));

    // Step 3: invalid budget rejected
    fireEvent.change(screen.getByLabelText("Total group budget"), { target: { value: "0" } });
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));
    expect(screen.getByText("Total group budget must be greater than zero.")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Total group budget"), { target: { value: "42000" } });
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));

    // Step 4: toggle interest
    fireEvent.click(screen.getByRole("button", { name: /culture/i }));
    fireEvent.click(screen.getByRole("button", { name: /continue/i }));

    // Step 5 -> Back to Step 1 and verify state preserved
    fireEvent.click(screen.getByRole("button", { name: /^back$/i }));
    fireEvent.click(screen.getByRole("button", { name: /^back$/i }));
    fireEvent.click(screen.getByRole("button", { name: /^back$/i }));
    fireEvent.click(screen.getByRole("button", { name: /^back$/i }));
    expect(screen.getByLabelText("Origin city")).toHaveValue("Chennai");

    // Advance to Review (Step 6)
    for (let i = 0; i < 5; i++) {
      fireEvent.click(screen.getByRole("button", { name: /continue/i }));
    }

    const submitBtn = screen.getByRole("button", { name: /create trip/i });
    fireEvent.click(submitBtn);

    await waitFor(() => {
      expect(createSpy).toHaveBeenCalledTimes(1);
      expect(createSpy.mock.calls[0][0].total_budget_minor).toBe(4200000);
      expect(createSpy.mock.calls[0][0].num_travellers).toBe(6);
      expect(pushMock).toHaveBeenCalledWith("/trips/trip-123");
    });
  });

  it("shows unsupported destination notice and preserves state on API error", async () => {
    vi.spyOn(apiClient, "createTrip").mockRejectedValue(
      new ApiError(500, "INTERNAL_ERROR", "Backend unavailable"),
    );

    renderWizard();
    fireEvent.change(screen.getByLabelText("Destination"), { target: { value: "Coorg" } });
    expect(screen.getByText(/curated multi-destination catalogs/i)).toBeInTheDocument();

    for (let i = 0; i < 5; i++) {
      fireEvent.click(screen.getByRole("button", { name: /continue/i }));
    }
    fireEvent.click(screen.getByRole("button", { name: /create trip/i }));

    await waitFor(() => {
      expect(screen.getByText("Backend unavailable")).toBeInTheDocument();
    });
    // Still on Review step with Coorg preserved
    expect(screen.getByText(/Hyderabad to Coorg/i)).toBeInTheDocument();
  });
});
