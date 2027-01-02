export type DataProvenance = "curated" | "estimated" | "simulated" | "cached" | "live";

export type TravelPace = "relaxed" | "moderate" | "packed";

export interface TripPreferences {
  transport_preference: string;
  accommodation_tier: string;
  interests: string[];
  pace: TravelPace;
  dietary_notes?: string | null;
  accessibility_notes?: string | null;
}

export interface TripCreateRequest {
  title?: string | null;
  origin: string;
  destination: string;
  start_date: string;
  end_date: string;
  num_travellers: number;
  total_budget_minor: number;
  currency: string;
  preferences: TripPreferences;
}

export interface TripSummary {
  id: string;
  title: string;
  origin: string;
  destination: string;
  start_date: string;
  end_date: string;
  duration_days: number;
  num_travellers: number;
  total_budget_minor: number;
  currency: string;
  active_version_id: string | null;
  is_demo: boolean;
  provenance: DataProvenance;
  created_at: string;
}

export interface TripResponse extends TripSummary {
  preferences: TripPreferences | null;
  data_availability_notice: string | null;
  updated_at: string;
}

export interface ScheduledActivity {
  id?: string | null;
  activity_id?: string | null;
  name: string;
  category: string;
  day_index: number;
  start_min: number;
  end_min: number;
  duration_min: number;
  travel_time_from_prev_min: number;
  cost_total_minor: number;
  currency: string;
  lat: number;
  lon: number;
  is_locked: boolean;
  is_outdoor: boolean;
  status: string;
  provenance: DataProvenance;
}

export interface ItineraryVersion {
  id: string;
  trip_id: string;
  parent_version_id: string | null;
  version_number: number;
  creation_reason: string;
  scheduled_activities: ScheduledActivity[];
  constraint_snapshot: Record<string, unknown>;
  validation_status: string;
  provenance: DataProvenance;
  is_active: boolean;
  created_at: string;
}

export interface CategoryBudgetBreakdown {
  category: string;
  estimated_minor: number;
  committed_minor: number;
  paid_minor: number;
  cancelled_net_minor: number;
  total_active_minor: number;
}

export interface DailyBudgetBreakdown {
  day_index: number;
  total_active_minor: number;
}

export interface ExpenseItem {
  id: string;
  trip_id: string;
  booking_id?: string | null;
  category: string;
  description: string;
  day_index?: number | null;
  amount_minor: number;
  refunded_minor: number;
  currency: string;
  status: string;
  is_non_refundable: boolean;
  provenance: DataProvenance;
}

export interface BudgetSummary {
  trip_id: string;
  currency: string;
  num_travellers: number;
  total_budget_minor: number;
  committed_costs_minor: number;
  estimated_remaining_costs_minor: number;
  actual_expenditure_minor: number;
  projected_total_expenditure_minor: number;
  emergency_reserve_minor: number;
  protected_emergency_reserve_minor: number;
  remaining_budget_minor: number;
  discretionary_remaining_minor: number;
  minimum_unavoidable_expenditure_minor: number;
  constraint_shortfall_minor: number;
  is_over_budget: boolean;
  over_budget_by_minor: number;
  utilization_percentage: number;
  per_person_projected_minor: number;
  per_person_budget_minor: number;
  category_breakdown: CategoryBudgetBreakdown[];
  daily_breakdown: DailyBudgetBreakdown[];
  accounting_notes: string[];
}

export interface HealthComponentScore {
  name: string;
  weight: number;
  raw_score: number;
  weighted_contribution: number;
  evaluated: boolean;
  observations: string[];
}

export interface TripHealthAssessment {
  trip_id: string;
  overall_score: number;
  assessment_status: "complete" | "provisional" | "incomplete";
  components: HealthComponentScore[];
  supporting_observations: string[];
  missing_information: string[];
  disclaimer: string;
  calculated_at: string;
}

export interface Booking {
  id: string;
  trip_id: string;
  booking_type: "transport" | "accommodation" | "activity";
  title: string;
  provider_ref?: string | null;
  origin?: string | null;
  destination?: string | null;
  start_at: string;
  end_at: string;
  cost_minor: number;
  currency: string;
  is_locked: boolean;
  status: string;
  delay_minutes: number;
  provenance: DataProvenance;
}

export interface TripDigitalTwin {
  trip: TripResponse;
  preferences: TripPreferences | null;
  transportation_bookings: Booking[];
  accommodation_bookings: Booking[];
  activity_bookings: Booking[];
  active_version: ItineraryVersion | null;
  scheduled_activities: ScheduledActivity[];
  all_expenses: ExpenseItem[];
  budget_summary: BudgetSummary;
  health_assessment: TripHealthAssessment;
  provenance_summary: string[];
  data_availability_notice: string | null;
  reconstructed_at: string;
}

export interface OptimizationResult {
  solver_status: "OPTIMAL" | "FEASIBLE" | "INFEASIBLE" | "UNKNOWN" | "MODEL_INVALID";
  scheduled_activities: ScheduledActivity[];
  total_travel_time_min: number;
  estimated_activity_cost_minor: number;
  projected_total_cost_minor: number;
  solver_runtime_ms: number;
  validation_report: {
    is_valid: boolean;
    summary: string;
  };
  warnings: string[];
  infeasibility_diagnostics: string[];
  suggested_relaxations: string[];
  proposal_id?: string | null;
  provenance: DataProvenance;
}

export interface ItineraryComparisonDiff {
  original_count: number;
  revised_count: number;
  activities_preserved: string[];
  activities_rescheduled: Array<{
    activity_id: string;
    name: string;
    from_day: number;
    to_day: number;
    from_start_min: number;
    to_start_min: number;
  }>;
  activities_removed: string[];
  activities_added: string[];
  activities_replaced: Array<{
    removed_id: string;
    removed_name: string;
    replacement_id: string;
    replacement_name: string;
    day_index: number;
  }>;
  original_budget_minor: number;
  revised_budget_minor: number;
  original_expenditure_minor: number;
  revised_expenditure_minor: number;
  expenditure_difference_minor: number;
  original_travel_duration_min: number;
  revised_travel_duration_min: number;
  fixed_bookings_preserved: string[];
  retention_percentage: number;
  explanation: string[];
}

export interface ProposalResponse {
  id: string;
  trip_id: string;
  base_version_id: string;
  trigger_type: string;
  summary: string;
  status: "pending" | "approved" | "rejected" | "stale";
  proposed_activities: ScheduledActivity[];
  comparison?: ItineraryComparisonDiff | null;
  validation_report?: { is_valid: boolean; summary: string } | null;
  solver_status?: string | null;
  created_at: string;
}

export interface ChatRequest {
  message: string;
  conversation_id?: string | null;
  request_id: string;
}

export interface ToolExecutionSummary {
  tool_name: string;
  duration_ms: number;
  cached_hit: boolean;
  side_effect: string;
  error?: string | null;
}

export interface ChatResponse {
  response_id: string;
  conversation_id: string;
  request_id: string;
  answer: string;
  provider_used?: string | null;
  model_used?: string | null;
  ai_available: boolean;
  ai_status: string;
  tools_executed: ToolExecutionSummary[];
  evidence: Record<string, unknown>;
  provenance: string[];
  warnings: string[];
  proposal_id?: string | null;
  requires_user_approval: boolean;
  active_state_modified: boolean;
  total_latency_ms: number;
}

export interface ConversationSummary {
  conversation_id: string;
  trip_id: string;
  message_count: number;
  created_at: string;
  last_message_at: string;
}

export interface ConversationMessage {
  id: string;
  trip_id: string;
  conversation_id: string;
  role: string;
  content: string;
  metadata: Array<Record<string, unknown>>;
  created_at: string;
}

export interface AIStatusSummary {
  ai_available: boolean;
  fallback_enabled: boolean;
  primary: { provider: string; model: string; configured: boolean; status: string };
  fallback?: { provider: string; model: string; configured: boolean; status: string } | null;
}

export type DisruptionType =
  | "transport_delay"
  | "transport_cancellation"
  | "activity_cancellation"
  | "venue_closure"
  | "weather_disruption"
  | "budget_reduction"
  | "activity_overrun"
  | "preference_change";

export interface DisruptionEventRequest {
  disruption_type: DisruptionType;
  description: string;
  target_id?: string | null;
  delay_minutes?: number | null;
  budget_reduction_minor?: number | null;
  new_budget_minor?: number | null;
  affected_day_index?: number | null;
  extra_duration_min?: number | null;
  new_interests?: string[] | null;
  confirmed_closure?: boolean;
  provenance?: DataProvenance;
}

export interface DisruptionImpactReport {
  disruption_type: DisruptionType;
  directly_affected_entity?: string | null;
  impacted_day_indices: number[];
  updated_arrival_min_day0?: number | null;
  updated_departure_min_last_day?: number | null;
  affected_activity_ids: string[];
  unaffected_activity_ids: string[];
  protected_booking_ids: string[];
  estimated_financial_impact_minor: number;
  is_advisory_only: boolean;
  summary: string;
  warnings: string[];
  provenance: DataProvenance;
}

export interface BudgetDiagnostics {
  requested_budget_minor: number;
  current_projected_expenditure_minor: number;
  projected_shortfall_minor: number;
  fixed_commitments_minor: number;
  protected_emergency_reserve_minor: number;
  minimum_protected_funding_minor: number;
  minimum_funding_shortfall_minor: number;
  is_proven_minimum: boolean;
  currency: string;
}

export interface SimulateRequest {
  event: DisruptionEventRequest;
  timeout_seconds?: number;
}

export interface SimulateResponse {
  simulation_id: string;
  base_version_id?: string | null;
  applied_event: DisruptionEventRequest;
  impact_report: DisruptionImpactReport;
  solver_status: OptimizationResult["solver_status"];
  validation_report: {
    is_valid: boolean;
    checks_run: string[];
    violations: Array<{ rule: string; severity: string; message: string }>;
    summary: string;
  };
  comparison: ItineraryComparisonDiff;
  scheduled_activities: ScheduledActivity[];
  solver_runtime_ms: number;
  infeasibility_diagnostics: string[];
  suggested_relaxations: string[];
  budget_diagnostics?: BudgetDiagnostics | null;
  active_state_modified: boolean;
  provenance: DataProvenance;
}

export interface RecoverRequest {
  event: DisruptionEventRequest;
  timeout_seconds?: number;
  allow_expansion?: boolean;
}

export interface RecoverResponse {
  impact_report: DisruptionImpactReport;
  optimization_result: OptimizationResult;
  proposal?: ProposalResponse | null;
  recovery_stage_used?: string | null;
  active_state_modified: boolean;
}

export interface SimulationHistoryItem {
  id: string;
  trip_id: string;
  base_version_id?: string | null;
  scenario_type: string;
  parameters: Record<string, unknown>;
  comparison_diff: ItineraryComparisonDiff;
  provenance: DataProvenance;
  created_at: string;
}

export interface DecisionLogItem {
  id: string;
  trip_id: string;
  version_id?: string | null;
  proposal_id?: string | null;
  trigger: string;
  input_summary: Record<string, unknown>;
  tools_executed: string[];
  affected_activities: string[];
  proposed_changes: Record<string, unknown>;
  validation_results: Record<string, unknown>;
  cost_delta_minor: number;
  sources: string[];
  approval_status: string;
  created_at: string;
}

export interface DailyWeatherForecast {
  date: string;
  temp_max_c?: number | null;
  temp_min_c?: number | null;
  apparent_temp_max_c?: number | null;
  precipitation_prob_pct?: number | null;
  precipitation_mm?: number | null;
  wind_speed_max_kmh?: number | null;
  weather_code?: number | null;
  condition_label: string;
  is_severe_rain: boolean;
}

export interface ActivityWeatherAdvisory {
  activity_id?: string | null;
  activity_name: string;
  day_index: number;
  date: string;
  is_outdoor: boolean;
  weather_sensitive: boolean;
  concern_level: "low_concern" | "moderate_concern" | "high_concern" | "insufficient_information";
  advisory_summary: string;
  recommended_action?: string | null;
  observation?: DailyWeatherForecast | null;
  horizon_status: string;
  provenance: string;
}

export interface TripWeatherReport {
  trip_id: string;
  destination: string;
  horizon_status:
    | "current_weather"
    | "available_forecast"
    | "outside_forecast_horizon"
    | "historical"
    | "simulated"
    | "unavailable";
  horizon_message?: string | null;
  provider: string;
  retrieved_at: string;
  cached: boolean;
  fallback_used: boolean;
  attribution: string;
  limitations: string[];
  daily_forecasts: DailyWeatherForecast[];
  advisories: ActivityWeatherAdvisory[];
}

export interface RouteGeometryResult {
  origin_id: string;
  dest_id: string;
  origin_name: string;
  dest_name: string;
  route_type: "road_route" | "estimated_connection" | "fixed_transport" | "unavailable";
  distance_km?: number | null;
  duration_min?: number | null;
  geometry_coords: Array<[number, number]>;
  mode: string;
  provider: string;
  provenance: DataProvenance;
  confidence: string;
  attribution: string;
  limitations: string[];
}

export interface DayRoutePlan {
  day_index: number;
  total_road_distance_km: number;
  total_travel_time_min: number;
  segments: RouteGeometryResult[];
  has_verified_road_geometry: boolean;
  has_estimated_fallback: boolean;
  attribution: string;
  limitations: string[];
}

export interface DestinationCandidate {
  canonical_name: string;
  display_name: string;
  country: string;
  state_or_region?: string | null;
  lat: number;
  lon: number;
  bounding_box?: number[] | null;
  timezone_hint?: string | null;
  provider: string;
  external_id?: string | null;
  provenance: string;
  is_broad_region: boolean;
  sub_destinations: string[];
}

export interface DestinationResolutionResult {
  query: string;
  status: "resolved" | "ambiguous" | "not_found" | "provider_unavailable";
  candidates: DestinationCandidate[];
  attribution: string;
  limitations: string[];
}

export interface DiscoveredActivityItem {
  activity_id: string;
  external_id?: string | null;
  name: string;
  destination: string;
  area: string;
  category: string;
  description: string;
  lat?: number | null;
  lon?: number | null;
  open_min: number;
  close_min: number;
  duration_min: number;
  cost_per_person_minor: number;
  cost_status: "verified_free" | "unknown_cost" | "curated" | "estimated" | "user_provided";
  currency: string;
  is_outdoor: boolean;
  weather_sensitive: boolean;
  is_backup_candidate: boolean;
  preference_match_score: number;
  source: string;
  source_url?: string | null;
  provenance: string;
}

export interface ActivityDiscoveryResponse {
  destination: string;
  resolved_lat?: number | null;
  resolved_lon?: number | null;
  data_source: string;
  limitations: string[];
  retrieved_at: string;
  activities: DiscoveredActivityItem[];
}

export interface BookingCreatePayload {
  booking_type: "transport" | "accommodation" | "activity";
  title: string;
  transport_subtype?: string | null;
  origin?: string | null;
  destination?: string | null;
  start_at: string;
  end_at: string;
  lat?: number | null;
  lon?: number | null;
  cost_minor: number;
  currency?: string;
  is_locked?: boolean;
  is_refundable?: boolean;
  status?: "planned" | "booked" | "delayed" | "cancelled";
  payment_status?: "paid" | "unpaid";
  notes?: string | null;
  category?: string;
  duration_min?: number | null;
  is_outdoor?: boolean;
  cost_basis?: "group" | "per_person";
}

export interface BookingUpdatePayload {
  title?: string;
  origin?: string | null;
  destination?: string | null;
  start_at?: string;
  end_at?: string;
  lat?: number | null;
  lon?: number | null;
  cost_minor?: number;
  is_locked?: boolean;
  is_refundable?: boolean;
  status?: "planned" | "booked" | "delayed" | "cancelled";
  payment_status?: "paid" | "unpaid";
  notes?: string | null;
}

export interface BookingMutationResult {
  booking: Booking;
  needs_replan: boolean;
  validation_report?: {
    is_valid: boolean;
    checks_run: string[];
    violations: Array<{ rule: string; severity: string; message: string }>;
    summary: string;
  } | null;
}

export interface BackupAlternative {
  activity_id: string;
  name: string;
  category: string;
  area: string;
  duration_min: number;
  cost_total_minor: number;
  currency: string;
  is_outdoor: boolean;
  distance_km?: number | null;
  reasons: string[];
  provenance: string;
  requires_validation_before_apply: boolean;
}

export interface ActivityBackupGroup {
  scheduled_activity_id?: string | null;
  scheduled_activity_name: string;
  day_index: number;
  alternatives: BackupAlternative[];
}
