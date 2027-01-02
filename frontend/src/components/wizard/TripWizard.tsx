"use client";

import React, { useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { z } from "zod";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Compass,
  Info,
  Landmark,
  MapPin,
  Mountain,
  Palmtree,
  Search,
  ShoppingBag,
  Sparkles,
  Trees,
  Utensils,
} from "lucide-react";
import { apiClient, ApiError } from "@/lib/api";
import { formatMinorCurrency, majorToMinorUnits } from "@/lib/currency";
import type {
  ActivityDiscoveryResponse,
  DestinationCandidate,
  DestinationResolutionResult,
  TravelPace,
  TripCreateRequest,
} from "@/lib/types";
import { useToast } from "@/components/providers/QueryProvider";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { ErrorState } from "@/components/ui/States";
import {
  BudgetInput,
  DateRangePicker,
  FormField,
  InterestCard,
  ProgressStepper,
  TravellerCounter,
} from "@/components/ui/TripComponents";

const STEPS = ["Destination", "Dates & Group", "Budget", "Interests", "Preferences", "Review"];

const INTEREST_OPTIONS = [
  { id: "nature", label: "Nature", desc: "Backwaters, hills, and wildlife", icon: <Trees className="h-4 w-4" /> },
  { id: "beaches", label: "Beaches", desc: "Coastal cliffs and sunsets", icon: <Palmtree className="h-4 w-4" /> },
  { id: "moderate_adventure", label: "Adventure", desc: "Treks, kayaking, and boating", icon: <Mountain className="h-4 w-4" /> },
  { id: "culture", label: "Culture", desc: "Museums, arts, and heritage", icon: <Compass className="h-4 w-4" /> },
  { id: "history", label: "History", desc: "Forts, palaces, and monuments", icon: <Landmark className="h-4 w-4" /> },
  { id: "food", label: "Food", desc: "Local markets and cuisine", icon: <Utensils className="h-4 w-4" /> },
  { id: "shopping", label: "Shopping", desc: "Spices, crafts, and bazaars", icon: <ShoppingBag className="h-4 w-4" /> },
  { id: "relaxation", label: "Relaxation", desc: "Slow mornings and scenic spots", icon: <Sparkles className="h-4 w-4" /> },
];

const step1Schema = z.object({
  origin: z.string().trim().min(1, "Origin city is required."),
  destination: z.string().trim().min(1, "Destination is required."),
  title: z.string().max(200).optional(),
});

const step2Schema = z
  .object({
    startDate: z.string().min(1, "Start date is required."),
    endDate: z.string().min(1, "End date is required."),
    numTravellers: z.number().int().min(1, "At least 1 traveller required.").max(50),
  })
  .refine((d) => d.endDate >= d.startDate, {
    message: "End date must be on or after start date.",
    path: ["endDate"],
  });

export function TripWizard() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { pushToast } = useToast();

  const [step, setStep] = useState(0);
  const [origin, setOrigin] = useState("Hyderabad");
  const [destination, setDestination] = useState("Kerala");
  const [title, setTitle] = useState("");
  const [startDate, setStartDate] = useState("2027-02-10");
  const [endDate, setEndDate] = useState("2027-02-14");
  const [numTravellers, setNumTravellers] = useState(5);
  const [budgetAmount, setBudgetAmount] = useState("37500");
  const [currency, setCurrency] = useState("INR");
  const [interests, setInterests] = useState<string[]>(["nature", "beaches", "moderate_adventure"]);
  const [pace, setPace] = useState<TravelPace>("moderate");
  const [transportPreference, setTransportPreference] = useState("train");
  const [accommodationTier, setAccommodationTier] = useState("budget");
  const [dietaryNotes, setDietaryNotes] = useState("");
  const [accessibilityNotes, setAccessibilityNotes] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [apiError, setApiError] = useState<string | null>(null);
  const [resolution, setResolution] = useState<DestinationResolutionResult | null>(null);
  const [selectedCandidate, setSelectedCandidate] = useState<DestinationCandidate | null>(null);
  const [discoverResult, setDiscoverResult] = useState<ActivityDiscoveryResponse | null>(null);
  const [selectedDiscoveredIds, setSelectedDiscoveredIds] = useState<string[]>([]);
  const [mustVisitIds, setMustVisitIds] = useState<string[]>([]);

  const resolveMutation = useMutation({
    mutationFn: (q: string) => apiClient.resolveDestination(q, 5),
    onSuccess: (res) => {
      setResolution(res);
      if (res.status === "resolved" && res.candidates.length === 1) {
        setSelectedCandidate(res.candidates[0]);
        setDestination(res.candidates[0].canonical_name);
      } else {
        setSelectedCandidate(null);
      }
    },
    onError: (err) => {
      pushToast({
        variant: "error",
        title: "Destination lookup failed",
        description: err instanceof ApiError ? err.message : "Could not resolve destination.",
      });
    },
  });

  const discoverMutation = useMutation({
    mutationFn: () =>
      apiClient.discoverActivities({
        destination: selectedCandidate?.canonical_name || destination.trim(),
        lat: selectedCandidate?.lat ?? null,
        lon: selectedCandidate?.lon ?? null,
        interests,
        limit: 12,
      }),
    onSuccess: (res) => {
      setDiscoverResult(res);
      setSelectedDiscoveredIds(res.activities.slice(0, 5).map((a) => a.activity_id));
    },
    onError: (err) => {
      pushToast({
        variant: "error",
        title: "Activity discovery failed",
        description: err instanceof ApiError ? err.message : "Could not discover activities.",
      });
    },
  });

  const durationDays = useMemo(() => {
    if (!startDate || !endDate || endDate < startDate) return 0;
    const s = new Date(`${startDate}T00:00:00Z`).getTime();
    const e = new Date(`${endDate}T00:00:00Z`).getTime();
    return Math.round((e - s) / 86_400_000) + 1;
  }, [startDate, endDate]);

  const budgetMinor = useMemo(() => {
    try {
      return majorToMinorUnits(budgetAmount);
    } catch {
      return null;
    }
  }, [budgetAmount]);

  const createMutation = useMutation({
    mutationFn: (payload: TripCreateRequest) => apiClient.createTrip(payload),
    onSuccess: async (created) => {
      if (discoverResult && selectedDiscoveredIds.length > 0) {
        const chosen = discoverResult.activities.filter((a) =>
          selectedDiscoveredIds.includes(a.activity_id),
        );
        for (let idx = 0; idx < chosen.length; idx += 1) {
          const item = chosen[idx];
          const dayOffset = idx % Math.max(1, durationDays);
          const dt = new Date(`${startDate}T09:00:00Z`);
          dt.setUTCDate(dt.getUTCDate() + dayOffset);
          const endDt = new Date(dt.getTime() + item.duration_min * 60_000);
          try {
            await apiClient.createBooking(created.id, {
              booking_type: "activity",
              title: item.name,
              destination: item.area || created.destination,
              start_at: dt.toISOString(),
              end_at: endDt.toISOString(),
              lat: item.lat ?? null,
              lon: item.lon ?? null,
              cost_minor: item.cost_per_person_minor * numTravellers,
              currency: created.currency,
              is_locked: mustVisitIds.includes(item.activity_id),
              status: "planned",
              payment_status: "unpaid",
              category: item.category,
              duration_min: item.duration_min,
              is_outdoor: item.is_outdoor,
            });
          } catch {
            // Non-fatal: user can add or edit activities inside the workspace
          }
        }
      }
      queryClient.invalidateQueries({ queryKey: ["trips"] });
      pushToast({
        variant: "success",
        title: "Trip created",
        description: `${created.title} is ready in your workspace.`,
      });
      router.push(`/trips/${created.id}`);
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to create trip. Please retry.";
      setApiError(msg);
      pushToast({ variant: "error", title: "Could not create trip", description: msg });
    },
  });

  const validateCurrentStep = (): boolean => {
    setErrors({});
    setApiError(null);

    if (step === 0) {
      const parsed = step1Schema.safeParse({ origin, destination, title });
      if (!parsed.success) {
        const nextErrs: Record<string, string> = {};
        parsed.error.issues.forEach((iss) => {
          nextErrs[String(iss.path[0])] = iss.message;
        });
        setErrors(nextErrs);
        return false;
      }
      return true;
    }

    if (step === 1) {
      const parsed = step2Schema.safeParse({ startDate, endDate, numTravellers });
      if (!parsed.success) {
        const nextErrs: Record<string, string> = {};
        parsed.error.issues.forEach((iss) => {
          nextErrs[String(iss.path[0])] = iss.message;
        });
        setErrors(nextErrs);
        return false;
      }
      return true;
    }

    if (step === 2) {
      try {
        const minor = majorToMinorUnits(budgetAmount);
        if (minor <= 0) {
          setErrors({ budget: "Total group budget must be greater than zero." });
          return false;
        }
        return true;
      } catch (e) {
        setErrors({ budget: e instanceof Error ? e.message : "Invalid budget amount." });
        return false;
      }
    }

    return true;
  };

  const handleNext = () => {
    if (validateCurrentStep()) {
      setStep((s) => Math.min(STEPS.length - 1, s + 1));
    }
  };

  const handleBack = () => {
    setErrors({});
    setApiError(null);
    setStep((s) => Math.max(0, s - 1));
  };

  const toggleInterest = (id: string) => {
    setInterests((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleSubmit = () => {
    if (createMutation.isPending) return;
    if (!validateCurrentStep() || budgetMinor === null) return;

    const payload: TripCreateRequest = {
      title: title.trim() || null,
      origin: origin.trim(),
      destination: destination.trim(),
      start_date: startDate,
      end_date: endDate,
      num_travellers: numTravellers,
      total_budget_minor: budgetMinor,
      currency,
      preferences: {
        transport_preference: transportPreference,
        accommodation_tier: accommodationTier,
        interests,
        pace,
        dietary_notes: dietaryNotes.trim() || null,
        accessibility_notes: accessibilityNotes.trim() || null,
      },
    };
    createMutation.mutate(payload);
  };

  return (
    <div className="mx-auto w-full max-w-3xl rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-10">
      <ProgressStepper steps={STEPS} currentStep={step} />

      {apiError && (
        <div className="mb-6">
          <ErrorState title="Submission error" message={apiError} onRetry={handleSubmit} />
        </div>
      )}

      {/* STEP 1: DESTINATION */}
      {step === 0 && (
        <div className="space-y-5">
          <div>
            <h2 className="font-display text-2xl font-bold text-[#102A43]">Where are you travelling?</h2>
            <p className="mt-1 text-sm text-[#64748B]">
              Tell us where you&apos;re starting from and where you&apos;d love to go.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField id="origin-input" label="Origin city" error={errors.origin}>
              <input
                id="origin-input"
                type="text"
                value={origin}
                onChange={(e) => setOrigin(e.target.value)}
                placeholder="Hyderabad"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
              />
            </FormField>
            <FormField id="destination-input" label="Destination" error={errors.destination}>
              <div className="flex gap-2">
                <input
                  id="destination-input"
                  type="text"
                  value={destination}
                  onChange={(e) => {
                    setDestination(e.target.value);
                    setResolution(null);
                    setSelectedCandidate(null);
                  }}
                  placeholder="e.g., Goa, Jaipur, Hyderabad, Kerala"
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
                />
                <SecondaryButton
                  onClick={() => {
                    if (destination.trim().length >= 2) {
                      resolveMutation.mutate(destination.trim());
                    }
                  }}
                  disabled={resolveMutation.isPending || destination.trim().length < 2}
                >
                  <Search className="h-4 w-4" aria-hidden="true" />
                  {resolveMutation.isPending ? "Searching..." : "Verify"}
                </SecondaryButton>
              </div>
            </FormField>
          </div>
          {resolution && (
            <div className="rounded-2xl border border-slate-200 bg-[#F8FAF9] p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-[#102A43]">
                  {resolution.status === "resolved" && "Destination verified"}
                  {resolution.status === "ambiguous" && "Multiple matching destinations found — please select one:"}
                  {resolution.status === "not_found" && "Destination not found in geocoder. You can still continue and add custom activities."}
                  {resolution.status === "provider_unavailable" && "Geocoder temporarily unavailable."}
                </span>
                <span className="text-[11px] text-[#64748B]">{resolution.attribution}</span>
              </div>
              {resolution.candidates.length > 0 && (
                <div className="mt-2.5 grid gap-2 sm:grid-cols-2">
                  {resolution.candidates.map((cand, idx) => {
                    const active =
                      selectedCandidate?.canonical_name === cand.canonical_name &&
                      selectedCandidate?.lat === cand.lat;
                    return (
                      <button
                        key={`${cand.canonical_name}-${idx}`}
                        type="button"
                        onClick={() => {
                          setSelectedCandidate(cand);
                          setDestination(cand.canonical_name);
                        }}
                        className={`flex items-start gap-2 rounded-xl border p-2.5 text-left transition-colors ${
                          active
                            ? "border-[#087F8C] bg-[#E6F4F5]/60 text-[#102A43]"
                            : "border-slate-200 bg-white text-[#64748B] hover:border-slate-300"
                        }`}
                      >
                        <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#087F8C]" />
                        <div className="min-w-0">
                          <div className="font-semibold text-[#102A43]">{cand.canonical_name}</div>
                          <div className="truncate text-[11px]">{cand.display_name}</div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          )}
          <FormField
            id="title-input"
            label="Trip name (optional)"
            hint="Leave blank to auto-generate from origin and destination."
          >
            <input
              id="title-input"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., Coastal Heritage Escape"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
            />
          </FormField>
          <div className="flex items-start gap-2.5 rounded-xl border border-[#087F8C]/25 bg-[#E6F4F5]/40 p-3.5 text-xs text-[#102A43]">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#087F8C]" aria-hidden="true" />
            <p>
              Reroute AI supports curated multi-destination catalogs (Kerala, Goa, Jaipur, Hyderabad)
              and OpenStreetMap discovery for other destinations, plus manual bookings and custom activities.
            </p>
          </div>
        </div>
      )}

      {/* STEP 2: DATES & TRAVELLERS */}
      {step === 1 && (
        <div className="space-y-5">
          <div>
            <h2 className="font-display text-2xl font-bold text-[#102A43]">When and with whom?</h2>
            <p className="mt-1 text-sm text-[#64748B]">
              Trip dates are inclusive. Duration and per-person budget estimates update automatically.
            </p>
          </div>
          <DateRangePicker
            startDate={startDate}
            endDate={endDate}
            onStartChange={setStartDate}
            onEndChange={setEndDate}
            startError={errors.startDate}
            endError={errors.endDate}
          />
          <TravellerCounter
            value={numTravellers}
            onChange={setNumTravellers}
            error={errors.numTravellers}
          />
          <div className="rounded-xl bg-slate-50 px-4 py-3 text-sm text-[#102A43]">
            Calculated trip duration:{" "}
            <span className="font-display font-bold text-[#087F8C]">
              {durationDays > 0 ? `${durationDays} day(s)` : "Invalid date range"}
            </span>
          </div>
        </div>
      )}

      {/* STEP 3: BUDGET */}
      {step === 2 && (
        <div className="space-y-5">
          <div>
            <h2 className="font-display text-2xl font-bold text-[#102A43]">Set your group budget</h2>
            <p className="mt-1 text-sm text-[#64748B]">
              Used as a hard constraint during itinerary optimization and disruption recovery.
            </p>
          </div>
          <BudgetInput
            amount={budgetAmount}
            currency={currency}
            onAmountChange={setBudgetAmount}
            onCurrencyChange={setCurrency}
            error={errors.budget}
          />
          {budgetMinor !== null && budgetMinor > 0 && (
            <div className="grid gap-3 rounded-2xl border border-slate-200 bg-slate-50 p-4 sm:grid-cols-2">
              <div>
                <p className="text-xs text-[#64748B]">Total group budget</p>
                <p className="mt-0.5 font-display text-lg font-bold text-[#102A43]">
                  {formatMinorCurrency(budgetMinor, currency)}
                </p>
              </div>
              <div>
                <p className="text-xs text-[#64748B]">Estimated per-person share</p>
                <p className="mt-0.5 font-display text-lg font-bold text-[#087F8C]">
                  {formatMinorCurrency(Math.floor(budgetMinor / numTravellers), currency)}
                </p>
              </div>
            </div>
          )}
        </div>
      )}

      {/* STEP 4: INTERESTS */}
      {step === 3 && (
        <div className="space-y-5">
          <div>
            <h2 className="font-display text-2xl font-bold text-[#102A43]">What do you enjoy?</h2>
            <p className="mt-1 text-sm text-[#64748B]">
              Select one or more interests to guide activity scoring.
            </p>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {INTEREST_OPTIONS.map((opt) => (
              <InterestCard
                key={opt.id}
                label={opt.label}
                description={opt.desc}
                icon={opt.icon}
                selected={interests.includes(opt.id)}
                onToggle={() => toggleInterest(opt.id)}
              />
            ))}
          </div>
        </div>
      )}

      {/* STEP 5: TRAVEL PREFERENCES */}
      {step === 4 && (
        <div className="space-y-5">
          <div>
            <h2 className="font-display text-2xl font-bold text-[#102A43]">Travel preferences</h2>
            <p className="mt-1 text-sm text-[#64748B]">
              Configure pacing, transportation, accommodation tier, and special notes.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-3">
            <FormField id="pace-select" label="Travel pace">
              <select
                id="pace-select"
                value={pace}
                onChange={(e) => setPace(e.target.value as TravelPace)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
              >
                <option value="relaxed">Relaxed (up to 2/day)</option>
                <option value="moderate">Moderate (up to 3/day)</option>
                <option value="packed">Packed (up to 4/day)</option>
              </select>
            </FormField>
            <FormField id="transport-select" label="Transport preference">
              <select
                id="transport-select"
                value={transportPreference}
                onChange={(e) => setTransportPreference(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
              >
                <option value="train">Train</option>
                <option value="flight">Flight</option>
                <option value="road">Road / Bus</option>
                <option value="any">Any</option>
              </select>
            </FormField>
            <FormField id="stay-select" label="Accommodation tier">
              <select
                id="stay-select"
                value={accommodationTier}
                onChange={(e) => setAccommodationTier(e.target.value)}
                className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
              >
                <option value="budget">Budget</option>
                <option value="midrange">Mid-range</option>
                <option value="premium">Premium</option>
              </select>
            </FormField>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <FormField id="dietary-notes" label="Dietary notes (optional)">
              <input
                id="dietary-notes"
                type="text"
                value={dietaryNotes}
                onChange={(e) => setDietaryNotes(e.target.value)}
                placeholder="e.g., Vegetarian options"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
              />
            </FormField>
            <FormField id="accessibility-notes" label="Accessibility notes (optional)">
              <input
                id="accessibility-notes"
                type="text"
                value={accessibilityNotes}
                onChange={(e) => setAccessibilityNotes(e.target.value)}
                placeholder="e.g., Minimal stairs"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
              />
            </FormField>
          </div>
        </div>
      )}

      {/* STEP 6: REVIEW */}
      {step === 5 && (
        <div className="space-y-5">
          <div>
            <h2 className="font-display text-2xl font-bold text-[#102A43]">Review your trip</h2>
            <p className="mt-1 text-sm text-[#64748B]">
              Confirm your details before creating your Trip Digital Twin.
            </p>
          </div>
          <dl className="grid gap-4 rounded-2xl border border-slate-200 bg-[#F8FAF9] p-5 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-xs font-medium text-[#64748B]">Route</dt>
              <dd className="mt-0.5 font-semibold text-[#102A43]">
                {origin} to {destination}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-[#64748B]">Dates & Duration</dt>
              <dd className="mt-0.5 font-semibold text-[#102A43]">
                {startDate} to {endDate} ({durationDays} days)
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-[#64748B]">Travellers</dt>
              <dd className="mt-0.5 font-semibold text-[#102A43]">{numTravellers}</dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-[#64748B]">Total Group Budget</dt>
              <dd className="mt-0.5 font-semibold text-[#087F8C]">
                {budgetMinor !== null ? formatMinorCurrency(budgetMinor, currency) : "Invalid"}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-[#64748B]">Pace / Transport / Stay</dt>
              <dd className="mt-0.5 font-semibold capitalize text-[#102A43]">
                {pace} • {transportPreference} • {accommodationTier}
              </dd>
            </div>
            <div>
              <dt className="text-xs font-medium text-[#64748B]">Interests</dt>
              <dd className="mt-0.5 font-semibold text-[#102A43]">
                {interests.length > 0 ? interests.join(", ") : "None selected"}
              </dd>
            </div>
          </dl>

          <div className="rounded-2xl border border-slate-200 bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-display text-sm font-bold text-[#102A43]">
                  Optional: Preview &amp; select activities for {destination}
                </h3>
                <p className="text-xs text-[#64748B]">
                  Discover real-world or curated places before creating your trip.
                </p>
              </div>
              <SecondaryButton
                onClick={() => discoverMutation.mutate()}
                disabled={discoverMutation.isPending}
              >
                <Compass className="h-4 w-4" aria-hidden="true" />
                {discoverMutation.isPending ? "Discovering..." : "Discover activities"}
              </SecondaryButton>
            </div>

            {discoverResult && (
              <div className="mt-3 space-y-2">
                {discoverResult.activities.length === 0 ? (
                  <p className="text-xs text-[#64748B]">
                    No activities returned yet. You can add custom activities in the workspace.
                  </p>
                ) : (
                  discoverResult.activities.slice(0, 8).map((act) => {
                    const checked = selectedDiscoveredIds.includes(act.activity_id);
                    const mustVisit = mustVisitIds.includes(act.activity_id);
                    return (
                      <div
                        key={act.activity_id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 px-3 py-2 text-xs"
                      >
                        <label className="flex items-center gap-2 font-medium text-[#102A43]">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() =>
                              setSelectedDiscoveredIds((prev) =>
                                prev.includes(act.activity_id)
                                  ? prev.filter((x) => x !== act.activity_id)
                                  : [...prev, act.activity_id],
                              )
                            }
                            className="rounded border-slate-300 text-[#087F8C]"
                          />
                          <span>{act.name}</span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-[#64748B]">
                            {act.cost_status === "unknown_cost"
                              ? "Cost unverified"
                              : act.cost_status === "verified_free"
                                ? "Free"
                                : formatMinorCurrency(act.cost_per_person_minor, act.currency)}
                          </span>
                        </label>
                        {checked && (
                          <label className="inline-flex items-center gap-1 text-[11px] text-[#087F8C]">
                            <input
                              type="checkbox"
                              checked={mustVisit}
                              onChange={() =>
                                setMustVisitIds((prev) =>
                                  prev.includes(act.activity_id)
                                    ? prev.filter((x) => x !== act.activity_id)
                                    : [...prev, act.activity_id],
                                )
                              }
                            />
                            Must-visit
                          </label>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* NAVIGATION CONTROLS */}
      <div className="mt-8 flex items-center justify-between border-t border-slate-100 pt-6">
        <SecondaryButton onClick={handleBack} disabled={step === 0 || createMutation.isPending}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Back
        </SecondaryButton>

        {step < STEPS.length - 1 ? (
          <PrimaryButton onClick={handleNext}>
            Continue
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </PrimaryButton>
        ) : (
          <PrimaryButton onClick={handleSubmit} isLoading={createMutation.isPending}>
            <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            Create trip
          </PrimaryButton>
        )}
      </div>
    </div>
  );
}
