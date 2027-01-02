import type {
  ActivityBackupGroup,
  ActivityDiscoveryResponse,
  AIStatusSummary,
  BookingCreatePayload,
  BookingMutationResult,
  BookingUpdatePayload,
  BudgetSummary,
  ChatRequest,
  ChatResponse,
  ConversationMessage,
  ConversationSummary,
  DayRoutePlan,
  DecisionLogItem,
  DestinationResolutionResult,
  ItineraryVersion,
  OptimizationResult,
  ProposalResponse,
  RecoverRequest,
  RecoverResponse,
  SimulateRequest,
  SimulateResponse,
  SimulationHistoryItem,
  TravelPace,
  TripCreateRequest,
  TripDigitalTwin,
  TripHealthAssessment,
  TripPreferences,
  TripResponse,
  TripSummary,
  TripWeatherReport,
} from "./types";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000/api/v1";

export class ApiError extends Error {
  public readonly status: number;
  public readonly code: string;
  public readonly details: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

async function request<T>(
  path: string,
  options: RequestInit & { timeoutMs?: number } = {},
): Promise<T> {
  const { timeoutMs = 15000, signal, headers, ...rest } = options;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  if (signal) {
    signal.addEventListener("abort", () => controller.abort(), { once: true });
  }

  try {
    const res = await fetch(`${API_BASE_URL}${path}`, {
      ...rest,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        ...(headers || {}),
      },
    });

    if (!res.ok) {
      let code = `HTTP_${res.status}`;
      let message = `Request failed with status ${res.status}`;
      let details: Record<string, unknown> = {};
      try {
        const errBody = await res.json();
        if (errBody?.error) {
          code = errBody.error.code || code;
          message = errBody.error.message || message;
          details = errBody.error.details || {};
        } else if (errBody?.detail) {
          message = typeof errBody.detail === "string" ? errBody.detail : JSON.stringify(errBody.detail);
        }
      } catch {
        // Non-JSON error body
      }
      throw new ApiError(res.status, code, message, details);
    }

    return (await res.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(408, "TIMEOUT", "The request timed out or was cancelled.");
    }
    throw new ApiError(
      0,
      "NETWORK_ERROR",
      "Unable to reach the Reroute AI backend server. Ensure FastAPI is running on port 8000.",
    );
  } finally {
    clearTimeout(timer);
  }
}

export const apiClient = {
  listTrips: (signal?: AbortSignal) => request<TripSummary[]>("/trips", { signal }),

  createTrip: (payload: TripCreateRequest, signal?: AbortSignal) =>
    request<TripResponse>("/trips", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    }),

  getTrip: (tripId: string, signal?: AbortSignal) => request<TripResponse>(`/trips/${tripId}`, { signal }),

  getDigitalTwin: (tripId: string, signal?: AbortSignal) =>
    request<TripDigitalTwin>(`/trips/${tripId}/digital-twin`, { signal }),

  getBudget: (tripId: string, signal?: AbortSignal) =>
    request<BudgetSummary>(`/trips/${tripId}/budget`, { signal }),

  getHealth: (tripId: string, signal?: AbortSignal) =>
    request<TripHealthAssessment>(`/trips/${tripId}/health`, { signal }),

  /** Invokes idempotent demo endpoint without reset=true. */
  loadKeralaDemo: (signal?: AbortSignal) =>
    request<TripDigitalTwin>("/demo/kerala", {
      method: "POST",
      signal,
    }),

  optimizePreview: (
    tripId: string,
    pace: TravelPace = "moderate",
    createProposal: boolean = true,
    signal?: AbortSignal,
  ) =>
    request<OptimizationResult>(`/trips/${tripId}/optimize`, {
      method: "POST",
      body: JSON.stringify({
        mode: "initial",
        pace,
        timeout_seconds: 5.0,
        create_proposal: createProposal,
      }),
      timeoutMs: 25000,
      signal,
    }),

  updateTripPreferences: (tripId: string, preferences: TripPreferences) =>
    request<TripResponse>(`/trips/${tripId}`, {
      method: "PATCH",
      body: JSON.stringify({ preferences }),
    }),

  renameTrip: (tripId: string, title: string) =>
    request<TripResponse>(`/trips/${tripId}`, {
      method: "PATCH",
      body: JSON.stringify({ title }),
    }),

  deleteTrip: (tripId: string) =>
    request<{ deleted: boolean; trip_id: string }>(`/trips/${tripId}`, {
      method: "DELETE",
    }),

  listProposals: (tripId: string, signal?: AbortSignal) =>
    request<ProposalResponse[]>(`/trips/${tripId}/proposals`, { signal }),

  getProposal: (tripId: string, proposalId: string, signal?: AbortSignal) =>
    request<ProposalResponse>(`/trips/${tripId}/proposals/${proposalId}`, { signal }),

  approveProposal: (tripId: string, proposalId: string) =>
    request<ItineraryVersion>(`/trips/${tripId}/proposals/${proposalId}/approve`, {
      method: "POST",
      timeoutMs: 20000,
    }),

  rejectProposal: (tripId: string, proposalId: string) =>
    request<ProposalResponse>(`/trips/${tripId}/proposals/${proposalId}/reject`, {
      method: "POST",
    }),

  getAiStatus: (signal?: AbortSignal) => request<AIStatusSummary>("/ai/status", { signal }),

  chatWithAgent: (tripId: string, payload: ChatRequest, signal?: AbortSignal) =>
    request<ChatResponse>(`/trips/${tripId}/chat`, {
      method: "POST",
      body: JSON.stringify(payload),
      timeoutMs: 45000,
      signal,
    }),

  listConversations: (tripId: string, signal?: AbortSignal) =>
    request<ConversationSummary[]>(`/trips/${tripId}/conversations`, { signal }),

  getConversationMessages: (tripId: string, conversationId: string, signal?: AbortSignal) =>
    request<ConversationMessage[]>(`/trips/${tripId}/conversations/${conversationId}/messages`, {
      signal,
    }),

  simulateScenario: (tripId: string, payload: SimulateRequest, signal?: AbortSignal) =>
    request<SimulateResponse>(`/trips/${tripId}/simulate`, {
      method: "POST",
      body: JSON.stringify(payload),
      timeoutMs: 25000,
      signal,
    }),

  recoverFromDisruption: (tripId: string, payload: RecoverRequest, signal?: AbortSignal) =>
    request<RecoverResponse>(`/trips/${tripId}/recover`, {
      method: "POST",
      body: JSON.stringify(payload),
      timeoutMs: 25000,
      signal,
    }),

  listSimulations: (tripId: string, signal?: AbortSignal) =>
    request<SimulationHistoryItem[]>(`/trips/${tripId}/simulations`, { signal }),

  listDecisions: (tripId: string, signal?: AbortSignal) =>
    request<DecisionLogItem[]>(`/trips/${tripId}/decisions`, { signal }),

  listVersions: (tripId: string, signal?: AbortSignal) =>
    request<ItineraryVersion[]>(`/trips/${tripId}/versions`, { signal }),

  getTripWeather: (tripId: string, signal?: AbortSignal) =>
    request<TripWeatherReport>(`/trips/${tripId}/weather`, { timeoutMs: 12000, signal }),

  getTripRoutes: (tripId: string, signal?: AbortSignal) =>
    request<DayRoutePlan[]>(`/trips/${tripId}/routes`, { timeoutMs: 15000, signal }),

  resolveDestination: (query: string, limit = 5, signal?: AbortSignal) =>
    request<DestinationResolutionResult>(
      `/destinations/resolve?query=${encodeURIComponent(query)}&limit=${limit}`,
      { timeoutMs: 12000, signal },
    ),

  discoverActivities: (
    params: {
      destination: string;
      lat?: number | null;
      lon?: number | null;
      interests?: string[];
      budget_per_person_minor?: number | null;
      limit?: number;
    },
    signal?: AbortSignal,
  ) =>
    request<ActivityDiscoveryResponse>("/destinations/discover", {
      method: "POST",
      body: JSON.stringify(params),
      timeoutMs: 20000,
      signal,
    }),

  createBooking: (tripId: string, payload: BookingCreatePayload) =>
    request<BookingMutationResult>(`/trips/${tripId}/bookings`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateBooking: (tripId: string, bookingId: string, payload: BookingUpdatePayload) =>
    request<BookingMutationResult>(`/trips/${tripId}/bookings/${bookingId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteBooking: (tripId: string, bookingId: string) =>
    request<{ deleted: boolean; booking_id: string }>(`/trips/${tripId}/bookings/${bookingId}`, {
      method: "DELETE",
    }),

  getTripBackups: (tripId: string, activityId?: string, signal?: AbortSignal) =>
    request<ActivityBackupGroup[]>(
      `/trips/${tripId}/backups${activityId ? `?activity_id=${encodeURIComponent(activityId)}` : ""}`,
      { signal },
    ),
};
