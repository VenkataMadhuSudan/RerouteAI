"use client";

import React, { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Calendar, MapPin, SlidersHorizontal, Users } from "lucide-react";
import { apiClient, ApiError } from "@/lib/api";
import { capitalizeWord, formatDateRange } from "@/lib/currency";
import type { TravelPace, TripDigitalTwin } from "@/lib/types";
import { useToast } from "@/components/providers/QueryProvider";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { DataProvenanceBadge, StatusBadge } from "@/components/ui/Badges";

export function DestinationHeader({
  twin,
}: {
  twin: TripDigitalTwin;
}) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [editingPace, setEditingPace] = useState(false);
  const [pace, setPace] = useState<TravelPace>(twin.preferences?.pace || "moderate");

  const isKeralaTrip =
    twin.trip.is_demo || twin.trip.destination.toLowerCase().includes("kerala");
  const coverSrc = twin.trip.is_demo ? "/images/kerala-hero.jpg" : "/images/kerala-munnar.jpg";

  const updatePrefsMutation = useMutation({
    mutationFn: (nextPace: TravelPace) =>
      apiClient.updateTripPreferences(twin.trip.id, {
        transport_preference: twin.preferences?.transport_preference || "any",
        accommodation_tier: twin.preferences?.accommodation_tier || "budget",
        interests: twin.preferences?.interests || [],
        pace: nextPace,
        dietary_notes: twin.preferences?.dietary_notes || null,
        accessibility_notes: twin.preferences?.accessibility_notes || null,
      }),
    onSuccess: () => {
      setEditingPace(false);
      queryClient.invalidateQueries({ queryKey: ["digital-twin", twin.trip.id] });
      pushToast({ variant: "success", title: "Preferences updated" });
    },
    onError: (err) => {
      pushToast({
        variant: "error",
        title: "Update failed",
        description: err instanceof ApiError ? err.message : "Could not save preferences.",
      });
    },
  });

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
      <div className="grid items-stretch md:grid-cols-12">
        <div className="relative h-32 md:col-span-3 md:h-auto">
          {isKeralaTrip ? (
            <img
              src={coverSrc}
              alt={`${twin.trip.destination} destination cover`}
              className="h-full w-full object-cover"
            />
          ) : (
            <div
              aria-label={`${twin.trip.destination} destination header`}
              className="flex h-full min-h-[120px] w-full flex-col items-center justify-center bg-gradient-to-br from-[#102A43] via-[#173B5E] to-[#087F8C] px-4 text-center text-white"
            >
              <MapPin className="h-7 w-7 text-teal-200" aria-hidden="true" />
              <span className="mt-1.5 font-display text-sm font-bold tracking-wide">
                {twin.trip.destination}
              </span>
            </div>
          )}
          <div className="absolute left-2.5 top-2.5">
            <DataProvenanceBadge provenance={twin.trip.provenance} isDemo={twin.trip.is_demo} />
          </div>
        </div>

        <div className="flex flex-col justify-between p-4 sm:px-5 sm:py-4 md:col-span-9">
          <div className="flex flex-wrap items-start justify-between gap-2.5">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge
                  label={
                    twin.active_version
                      ? `Itinerary v${twin.active_version.version_number}`
                      : "Itinerary pending"
                  }
                  tone={twin.active_version ? "success" : "warning"}
                />
                {twin.preferences && (
                  <StatusBadge label={`${capitalizeWord(twin.preferences.pace)} pace`} tone="neutral" />
                )}
              </div>
              <h1 className="mt-1.5 font-display text-xl font-extrabold text-[#102A43] sm:text-2xl">
                {twin.trip.title}
              </h1>
              <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#64748B] sm:text-sm">
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="h-3.5 w-3.5 text-[#087F8C]" aria-hidden="true" />
                  {twin.trip.origin} to {twin.trip.destination}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Calendar className="h-3.5 w-3.5 text-[#087F8C]" aria-hidden="true" />
                  {formatDateRange(twin.trip.start_date, twin.trip.end_date)} ({twin.trip.duration_days} days)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Users className="h-3.5 w-3.5 text-[#087F8C]" aria-hidden="true" />
                  {twin.trip.num_travellers} travellers
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <SecondaryButton
                onClick={() => setEditingPace((e) => !e)}
                className="px-3 py-1.5 text-xs"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                Edit preferences
              </SecondaryButton>
            </div>
          </div>

          {editingPace && (
            <div className="mt-4 flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-[#F8FAF9] p-3">
              <label htmlFor="edit-pace" className="text-xs font-semibold text-[#102A43]">
                Travel pace:
              </label>
              <select
                id="edit-pace"
                value={pace}
                onChange={(e) => setPace(e.target.value as TravelPace)}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-[#102A43]"
              >
                <option value="relaxed">Relaxed (up to 2/day)</option>
                <option value="moderate">Moderate (up to 3/day)</option>
                <option value="packed">Packed (up to 4/day)</option>
              </select>
              <PrimaryButton
                onClick={() => updatePrefsMutation.mutate(pace)}
                isLoading={updatePrefsMutation.isPending}
                className="px-3 py-1.5 text-xs"
              >
                Save
              </PrimaryButton>
              <SecondaryButton
                onClick={() => setEditingPace(false)}
                className="px-3 py-1.5 text-xs"
              >
                Cancel
              </SecondaryButton>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
