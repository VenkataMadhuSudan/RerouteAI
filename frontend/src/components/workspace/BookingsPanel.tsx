"use client";

import React, { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Building2,
  Calendar,
  Compass,
  Pencil,
  Plus,
  Trash2,
  TrainFront,
  X,
} from "lucide-react";
import { apiClient, ApiError } from "@/lib/api";
import type { Booking, BookingCreatePayload } from "@/lib/types";
import { formatMinorCurrency, majorToMinorUnits } from "@/lib/currency";
import { useToast } from "@/components/providers/QueryProvider";
import { DataProvenanceBadge, StatusBadge } from "@/components/ui/Badges";
import { PrimaryButton, SecondaryButton } from "@/components/ui/Buttons";
import { ConfirmationDialog, EmptyState } from "@/components/ui/States";

function formatUtcDateTime(iso: string): string {
  const dt = new Date(iso);
  return dt.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZone: "UTC",
  });
}

export function BookingsPanel({
  tripId,
  startDate,
  currency,
  transport,
  accommodation,
  activityBookings = [],
  isDemo,
}: {
  tripId: string;
  startDate: string;
  currency: string;
  transport: Booking[];
  accommodation: Booking[];
  activityBookings?: Booking[];
  isDemo: boolean;
}) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Booking | null>(null);

  const [bookingType, setBookingType] = useState<"transport" | "accommodation" | "activity">("transport");
  const [title, setTitle] = useState("");
  const [origin, setOrigin] = useState("");
  const [destination, setDestination] = useState("");
  const [startAt, setStartAt] = useState(`${startDate}T09:00`);
  const [endAt, setEndAt] = useState(`${startDate}T11:00`);
  const [costMajor, setCostMajor] = useState("0");
  const [paymentStatus, setPaymentStatus] = useState<"paid" | "unpaid">("paid");
  const [isLocked, setIsLocked] = useState(true);
  const [category, setCategory] = useState("culture");
  const [isOutdoor, setIsOutdoor] = useState(true);

  const resetForm = () => {
    setEditingId(null);
    setTitle("");
    setOrigin("");
    setDestination("");
    setStartAt(`${startDate}T09:00`);
    setEndAt(`${startDate}T11:00`);
    setCostMajor("0");
    setPaymentStatus("paid");
    setIsLocked(true);
    setCategory("culture");
    setIsOutdoor(true);
  };

  const createMutation = useMutation({
    mutationFn: (payload: BookingCreatePayload) => apiClient.createBooking(tripId, payload),
    onSuccess: (res) => {
      setFormOpen(false);
      resetForm();
      queryClient.invalidateQueries({ queryKey: ["digital-twin", tripId] });
      pushToast({
        variant: res.needs_replan ? "info" : "success",
        title: res.needs_replan ? "Booking saved (replan recommended)" : "Booking added",
        description: res.needs_replan
          ? "This booking conflicts with your active itinerary. Open What-if Lab or regenerate."
          : `${res.booking.title} synced with your trip budget.`,
      });
    },
    onError: (err) => {
      pushToast({
        variant: "error",
        title: "Could not save booking",
        description: err instanceof ApiError ? err.message : "Invalid booking details.",
      });
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, costMinor }: { id: string; costMinor: number }) =>
      apiClient.updateBooking(tripId, id, {
        title: title.trim(),
        origin: origin.trim() || null,
        destination: destination.trim() || null,
        start_at: new Date(startAt).toISOString(),
        end_at: new Date(endAt).toISOString(),
        cost_minor: costMinor,
        is_locked: isLocked,
        payment_status: paymentStatus,
      }),
    onSuccess: (res) => {
      setFormOpen(false);
      resetForm();
      queryClient.invalidateQueries({ queryKey: ["digital-twin", tripId] });
      pushToast({
        variant: res.needs_replan ? "info" : "success",
        title: "Booking updated",
        description: res.needs_replan
          ? "Updated booking created a schedule conflict."
          : `${res.booking.title} updated.`,
      });
    },
    onError: (err) => {
      pushToast({
        variant: "error",
        title: "Update failed",
        description: err instanceof ApiError ? err.message : "Could not update booking.",
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (bookingId: string) => apiClient.deleteBooking(tripId, bookingId),
    onSuccess: () => {
      setDeleteTarget(null);
      queryClient.invalidateQueries({ queryKey: ["digital-twin", tripId] });
      pushToast({ variant: "info", title: "Booking removed" });
    },
    onError: (err) => {
      setDeleteTarget(null);
      pushToast({
        variant: "error",
        title: "Delete failed",
        description: err instanceof ApiError ? err.message : "Could not remove booking.",
      });
    },
  });

  const handleEdit = (b: Booking) => {
    setEditingId(b.id);
    setBookingType(b.booking_type as "transport" | "accommodation" | "activity");
    setTitle(b.title);
    setOrigin(b.origin || "");
    setDestination(b.destination || "");
    setStartAt(b.start_at.slice(0, 16));
    setEndAt(b.end_at.slice(0, 16));
    setCostMajor(String(b.cost_minor / 100));
    setIsLocked(b.is_locked);
    setFormOpen(true);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    let costMinor = 0;
    try {
      costMinor = majorToMinorUnits(costMajor || "0");
    } catch {
      pushToast({ variant: "error", title: "Invalid cost amount" });
      return;
    }

    if (editingId) {
      updateMutation.mutate({ id: editingId, costMinor });
      return;
    }

    createMutation.mutate({
      booking_type: bookingType,
      title: title.trim(),
      origin: origin.trim() || null,
      destination: destination.trim() || null,
      start_at: new Date(startAt).toISOString(),
      end_at: new Date(endAt).toISOString(),
      cost_minor: costMinor,
      currency,
      is_locked: isLocked,
      status: "booked",
      payment_status: paymentStatus,
      category,
      is_outdoor: isOutdoor,
    });
  };

  const renderSection = (
    heading: string,
    icon: React.ReactNode,
    items: Booking[],
  ) => (
    <div className="space-y-3">
      <h3 className="flex items-center gap-2 font-display text-base font-bold text-[#102A43]">
        {icon}
        {heading} ({items.length})
      </h3>
      {items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-slate-50/70 p-4 text-xs text-[#64748B]">
          None added yet.
        </div>
      ) : (
        items.map((b) => (
          <div key={b.id} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <DataProvenanceBadge provenance={b.provenance} />
              <div className="flex items-center gap-1.5">
                <StatusBadge label={b.status} tone={b.status === "booked" ? "success" : "neutral"} />
                {b.is_locked && <StatusBadge label="Protected" tone="info" />}
                <button
                  type="button"
                  onClick={() => handleEdit(b)}
                  aria-label={`Edit ${b.title}`}
                  className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-[#102A43]"
                >
                  <Pencil className="h-3.5 w-3.5" />
                </button>
                <button
                  type="button"
                  onClick={() => setDeleteTarget(b)}
                  aria-label={`Delete ${b.title}`}
                  className="rounded-lg p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
            <h4 className="mt-2 font-display text-sm font-bold text-[#102A43]">{b.title}</h4>
            {(b.origin || b.destination) && (
              <p className="mt-1 text-xs text-[#64748B]">
                {b.origin || "Origin"} to {b.destination || "Destination"}
              </p>
            )}
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2.5 text-xs">
              <span className="inline-flex items-center gap-1 text-[#64748B]">
                <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                {formatUtcDateTime(b.start_at)} – {formatUtcDateTime(b.end_at)} UTC
              </span>
              <span className="font-bold text-[#102A43]">
                {formatMinorCurrency(b.cost_minor, b.currency)}
              </span>
            </div>
          </div>
        ))
      )}
    </div>
  );

  const allCount = transport.length + accommodation.length + activityBookings.length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-lg font-bold text-[#102A43]">
            Bookings &amp; custom activities
          </h2>
          <p className="text-xs text-[#64748B]">
            Add your own flights, trains, hotels, or must-visit custom activities. Costs sync automatically with your budget.
          </p>
        </div>
        <PrimaryButton
          onClick={() => {
            resetForm();
            setFormOpen(true);
          }}
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          Add booking or activity
        </PrimaryButton>
      </div>

      {isDemo && (
        <div className="rounded-2xl border border-[#087F8C]/25 bg-[#E6F4F5]/40 p-4 text-xs text-[#102A43]">
          <strong>Demonstration bookings:</strong> Train schedules, stays, and prices below are illustrative
          curated/estimated records—not live external reservations.
        </div>
      )}

      {formOpen && (
        <form
          onSubmit={handleSubmit}
          className="rounded-2xl border border-[#087F8C]/30 bg-[#F8FAF9] p-5 shadow-xs space-y-4"
        >
          <div className="flex items-center justify-between">
            <h3 className="font-display text-base font-bold text-[#102A43]">
              {editingId ? "Edit booking" : "Add booking or custom activity"}
            </h3>
            <button
              type="button"
              onClick={() => setFormOpen(false)}
              className="rounded-lg p-1 text-slate-400 hover:bg-slate-200"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <label className="text-xs font-medium text-[#102A43]">
              Type
              <select
                value={bookingType}
                disabled={Boolean(editingId)}
                onChange={(e) => setBookingType(e.target.value as "transport" | "accommodation" | "activity")}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              >
                <option value="transport">Transport (Train/Flight)</option>
                <option value="accommodation">Accommodation</option>
                <option value="activity">Custom Activity</option>
              </select>
            </label>
            <label className="text-xs font-medium text-[#102A43] sm:col-span-2">
              Title
              <input
                type="text"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., IndiGo 6E-412 or Fort Aguada Sunset"
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </label>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <label className="text-xs font-medium text-[#102A43]">
              Origin / Area
              <input
                type="text"
                value={origin}
                onChange={(e) => setOrigin(e.target.value)}
                placeholder="Optional"
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </label>
            <label className="text-xs font-medium text-[#102A43]">
              Destination / Venue
              <input
                type="text"
                value={destination}
                onChange={(e) => setDestination(e.target.value)}
                placeholder="Optional"
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </label>
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <label className="text-xs font-medium text-[#102A43]">
              Start (UTC)
              <input
                type="datetime-local"
                required
                value={startAt}
                onChange={(e) => setStartAt(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </label>
            <label className="text-xs font-medium text-[#102A43]">
              End (UTC)
              <input
                type="datetime-local"
                required
                value={endAt}
                onChange={(e) => setEndAt(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </label>
            <label className="text-xs font-medium text-[#102A43]">
              Total cost ({currency})
              <input
                type="number"
                min="0"
                step="1"
                value={costMajor}
                onChange={(e) => setCostMajor(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm"
              />
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-4 text-xs text-[#102A43]">
            <label className="inline-flex items-center gap-1.5">
              <input
                type="checkbox"
                checked={isLocked}
                onChange={(e) => setIsLocked(e.target.checked)}
                className="rounded border-slate-300 text-[#087F8C]"
              />
              Protect / keep fixed in schedule
            </label>
            <label className="inline-flex items-center gap-1.5">
              <span>Payment:</span>
              <select
                value={paymentStatus}
                onChange={(e) => setPaymentStatus(e.target.value as "paid" | "unpaid")}
                className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-xs"
              >
                <option value="paid">Paid</option>
                <option value="unpaid">Unpaid / Committed</option>
              </select>
            </label>
            {bookingType === "activity" && !editingId && (
              <label className="inline-flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={isOutdoor}
                  onChange={(e) => setIsOutdoor(e.target.checked)}
                  className="rounded border-slate-300 text-[#087F8C]"
                />
                Outdoor activity
              </label>
            )}
          </div>

          <div className="flex justify-end gap-2">
            <SecondaryButton onClick={() => setFormOpen(false)}>Cancel</SecondaryButton>
            <PrimaryButton
              type="submit"
              isLoading={createMutation.isPending || updateMutation.isPending}
            >
              {editingId ? "Save changes" : "Save booking"}
            </PrimaryButton>
          </div>
        </form>
      )}

      {allCount === 0 && !formOpen ? (
        <EmptyState
          title="No transportation, stay, or custom bookings yet"
          description="Add your flights, trains, hotels, or must-visit custom activities so the optimizer protects them and updates your budget."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          {renderSection(
            "Transportation",
            <TrainFront className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />,
            transport,
          )}
          {renderSection(
            "Accommodation",
            <Building2 className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />,
            accommodation,
          )}
          {renderSection(
            "Custom Activities",
            <Compass className="h-4 w-4 text-[#087F8C]" aria-hidden="true" />,
            activityBookings,
          )}
        </div>
      )}

      <ConfirmationDialog
        open={Boolean(deleteTarget)}
        title="Delete booking?"
        description={
          deleteTarget
            ? `Remove "${deleteTarget.title}" and its linked budget expense?`
            : ""
        }
        confirmLabel="Delete booking"
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => {
          if (deleteTarget) deleteMutation.mutate(deleteTarget.id);
        }}
      />
    </div>
  );
}
