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
  Mountain,
  Palmtree,
  ShoppingBag,
  Sparkles,
  Trees,
  Utensils,
} from "lucide-react";
import { apiClient, ApiError } from "@/lib/api";
import { formatMinorCurrency, majorToMinorUnits } from "@/lib/currency";
import type { TravelPace, TripCreateRequest } from "@/lib/types";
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
    onSuccess: (created) => {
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

  const isNonCuratedDest = destination.trim().toLowerCase() !== "kerala";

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
              Enter your starting city and destination to initialize your Trip Digital Twin.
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
              <input
                id="destination-input"
                type="text"
                value={destination}
                onChange={(e) => setDestination(e.target.value)}
                placeholder="Kerala"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
              />
            </FormField>
          </div>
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
              placeholder="e.g., Monsoon Backwaters Escape"
              className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
            />
          </FormField>
          {destination.trim() && isNonCuratedDest && (
            <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-[#FFFBEB] p-3.5 text-xs text-[#92400E]">
              <Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <p>
                Our curated demonstration catalog currently covers <strong>Kerala</strong>. You can
                still create a trip for <strong>{destination}</strong>—the workspace will clearly
                display a data-availability notice instead of fabricating activities.
              </p>
            </div>
          )}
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
