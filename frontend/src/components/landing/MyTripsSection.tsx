"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { apiClient, ApiError } from "@/lib/api";
import { PrimaryButton } from "@/components/ui/Buttons";
import { EmptyState, ErrorState, LoadingSkeleton } from "@/components/ui/States";
import { TripCard } from "@/components/ui/TripComponents";

export function MyTripsSection() {
  const {
    data: trips,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["trips"],
    queryFn: ({ signal }) => apiClient.listTrips(signal),
  });

  return (
    <section id="my-trips" className="border-t border-slate-200/80 bg-white py-16 sm:py-20">
      <div className="mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-[#087F8C]">
              Active Workspace
            </p>
            <h2 className="mt-1 font-display text-2xl font-bold text-[#102A43] sm:text-3xl">
              My trips
            </h2>
            <p className="mt-1.5 text-sm text-[#64748B]">
              Open an existing itinerary or launch the Kerala demonstration trip in our single-workspace environment.
            </p>
          </div>
          <Link href="/new">
            <PrimaryButton>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Create new trip
            </PrimaryButton>
          </Link>
        </div>

        <div className="mt-8">
          {isLoading && <LoadingSkeleton rows={2} />}

          {isError && (
            <ErrorState
              title="Unable to load trips"
              message={
                error instanceof ApiError
                  ? error.message
                  : "Could not retrieve trips from the backend."
              }
              onRetry={() => refetch()}
            />
          )}

          {!isLoading && !isError && trips && trips.length === 0 && (
            <EmptyState
              title="No trips created yet"
              description="Start by planning a new trip or exploring the pre-configured Kerala 5-day demonstration itinerary."
              action={
                <Link href="/new">
                  <PrimaryButton>Plan your first trip</PrimaryButton>
                </Link>
              }
            />
          )}

          {!isLoading && !isError && trips && trips.length > 0 && (
            <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
              {trips.map((trip) => (
                <TripCard key={trip.id} trip={trip} />
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
