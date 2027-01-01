"use client";

import React, { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Bot, Calendar, MapPin, SlidersHorizontal, Users } from "lucide-react";
import { apiClient, ApiError } from "@/lib/api";
import type { TravelPace, TripDigitalTwin } from "@/lib/types";
import { useToast } from "@/components/providers/QueryProvider";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { DataProvenanceBadge, StatusBadge } from "@/components/ui/Badges";

export function DestinationHeader({
  twin,
  onToggleAssistant,
  assistantOpen,
}: {
  twin: TripDigitalTwin;
  onToggleAssistant: () => void;
  assistantOpen: boolean;
}) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [editingPace, setEditingPace] = useState(false);
  const [pace, setPace] = useState<TravelPace>(twin.preferences?.pace || "moderate");

  const isKerala = twin.trip.destination.toLowerCase().includes("kerala");
  const coverSrc = isKerala ? "/images/kerala-hero.jpg" : "/images/kerala-munnar.jpg";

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
    <div className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-xs">
      <div className="grid items-stretch md:grid-cols-12">
        <div className="relative h-40 md:col-span-4 md:h-auto">
          <img
            src={coverSrc}
            alt={`${twin.trip.destination} destination cover`}
            className="h-full w-full object-cover"
          />
          <div className="absolute left-3 top-3">
            <DataProvenanceBadge provenance={twin.trip.provenance} isDemo={twin.trip.is_demo} />
          </div>
        </div>

        <div className="flex flex-col justify-between p-5 sm:p-6 md:col-span-8">
          <div className="flex flex-wrap items-start justify-between gap-3">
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
                  <StatusBadge label={`${twin.preferences.pace} pace`} tone="neutral" />
                )}
              </div>
              <h1 className="mt-2 font-display text-2xl font-extrabold text-[#102A43] sm:text-3xl">
                {twin.trip.title}
              </h1>
              <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-[#64748B]">
                <span className="inline-flex items-center gap-1.5">
                  <MapPin className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
                  {twin.trip.origin} to {twin.trip.destination}
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Calendar className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
                  {twin.trip.start_date} – {twin.trip.end_date} ({twin.trip.duration_days} days)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <Users className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />
                  {twin.trip.num_travellers} travellers
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <SecondaryButton
                onClick={() => setEditingPace((e) => !e)}
                className="px-3.5 py-2 text-xs"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                Edit preferences
              </SecondaryButton>
              <PrimaryButton onClick={onToggleAssistant} className="px-4 py-2 text-xs">
                <Bot className="h-3.5 w-3.5" aria-hidden="true" />
                {assistantOpen ? "Hide Assistant" : "AI Assistant"}
              </PrimaryButton>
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
