"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRight,
  Calendar,
  Check,
  MapPin,
  Minus,
  MoreVertical,
  Pencil,
  Plus,
  Trash2,
  Users,
} from "lucide-react";
import { apiClient, ApiError } from "@/lib/api";
import type { TripSummary } from "@/lib/types";
import { formatDateRange, formatMinorCurrency } from "@/lib/currency";
import { useToast } from "@/components/providers/QueryProvider";
import { PrimaryButton, SecondaryButton } from "./Buttons";
import { DataProvenanceBadge, StatusBadge } from "./Badges";
import { ConfirmationDialog } from "./States";

export function TripCard({ trip }: { trip: TripSummary }) {
  const queryClient = useQueryClient();
  const { pushToast } = useToast();
  const isKeralaTrip = trip.is_demo || trip.destination.toLowerCase().includes("kerala");
  const coverSrc = trip.is_demo ? "/images/kerala-hero.jpg" : "/images/kerala-munnar.jpg";

  const [menuOpen, setMenuOpen] = useState(false);
  const [renameOpen, setRenameOpen] = useState(false);
  const [nextTitle, setNextTitle] = useState(trip.title);
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!menuOpen) return;
    const onDocClick = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, [menuOpen]);

  const renameMutation = useMutation({
    mutationFn: (title: string) => apiClient.renameTrip(trip.id, title.trim()),
    onSuccess: (updated) => {
      setRenameOpen(false);
      queryClient.invalidateQueries({ queryKey: ["trips"] });
      queryClient.invalidateQueries({ queryKey: ["digital-twin", trip.id] });
      pushToast({ variant: "success", title: "Trip renamed", description: updated.title });
    },
    onError: (err) => {
      pushToast({
        variant: "error",
        title: "Rename failed",
        description: err instanceof ApiError ? err.message : "Could not rename trip.",
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: () => apiClient.deleteTrip(trip.id),
    onSuccess: () => {
      setDeleteConfirmOpen(false);
      queryClient.invalidateQueries({ queryKey: ["trips"] });
      pushToast({ variant: "info", title: "Trip deleted", description: trip.title });
    },
    onError: (err) => {
      setDeleteConfirmOpen(false);
      pushToast({
        variant: "error",
        title: "Delete failed",
        description: err instanceof ApiError ? err.message : "Could not delete trip.",
      });
    },
  });

  return (
    <div className="group relative flex flex-col justify-between overflow-visible rounded-2xl border border-slate-200 bg-white shadow-xs transition-all hover:border-[#087F8C]/50 hover:shadow-md">
      <div>
        <Link href={`/trips/${trip.id}`} className="block overflow-hidden rounded-t-2xl">
          <div className="relative h-36 w-full overflow-hidden bg-slate-100">
            {isKeralaTrip ? (
              <img
                src={coverSrc}
                alt={`${trip.destination} travel cover`}
                className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
              />
            ) : (
              <div
                aria-label={`${trip.destination} destination placeholder`}
                className="flex h-full w-full flex-col items-center justify-center bg-gradient-to-br from-[#102A43] via-[#173B5E] to-[#087F8C] px-4 text-center text-white"
              >
                <MapPin className="h-7 w-7 text-teal-200" aria-hidden="true" />
                <span className="mt-1.5 font-display text-sm font-bold tracking-wide">
                  {trip.destination}
                </span>
              </div>
            )}
            <div className="absolute inset-x-0 bottom-0 h-14 bg-gradient-to-t from-slate-900/50 to-transparent" />
            <div className="absolute left-3 top-3 flex flex-wrap items-center gap-1.5">
              <DataProvenanceBadge provenance={trip.provenance} isDemo={trip.is_demo} />
            </div>
            <div className="absolute right-3 top-3">
              <StatusBadge
                label={trip.active_version_id ? "Itinerary ready" : "Itinerary pending"}
                tone={trip.active_version_id ? "success" : "warning"}
              />
            </div>
          </div>
        </Link>

        <div className="p-5 pb-0">
          <div className="flex items-start justify-between gap-2">
            <Link href={`/trips/${trip.id}`} className="min-w-0 flex-1">
              <h3 className="font-display text-lg font-bold text-[#102A43] group-hover:text-[#087F8C]">
                {trip.title}
              </h3>
            </Link>

            <div className="relative" ref={menuRef}>
              <button
                type="button"
                aria-label={`Trip actions for ${trip.title}`}
                aria-expanded={menuOpen}
                onClick={() => setMenuOpen((o) => !o)}
                className="rounded-lg p-1.5 text-[#64748B] transition-colors hover:bg-slate-100 hover:text-[#102A43]"
              >
                <MoreVertical className="h-4 w-4" aria-hidden="true" />
              </button>

              {menuOpen && (
                <div
                  role="menu"
                  className="absolute right-0 top-9 z-30 w-48 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg"
                >
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setMenuOpen(false);
                      setNextTitle(trip.title);
                      setRenameOpen(true);
                    }}
                    className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs font-semibold text-[#102A43] hover:bg-slate-100"
                  >
                    <Pencil className="h-3.5 w-3.5 text-[#087F8C]" aria-hidden="true" />
                    Rename trip
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    disabled={trip.is_demo}
                    title={
                      trip.is_demo
                        ? "The canonical demonstration trip cannot be deleted."
                        : "Delete trip"
                    }
                    onClick={() => {
                      if (trip.is_demo) return;
                      setMenuOpen(false);
                      setDeleteConfirmOpen(true);
                    }}
                    className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs font-semibold ${
                      trip.is_demo
                        ? "cursor-not-allowed text-slate-400"
                        : "text-[#991B1B] hover:bg-[#FEF2F2]"
                    }`}
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    {trip.is_demo ? "Delete (Demo protected)" : "Delete trip"}
                  </button>
                </div>
              )}
            </div>
          </div>

          <p className="mt-1 flex items-center gap-1.5 text-sm text-[#64748B]">
            <MapPin className="h-4 w-4 shrink-0 text-[#087F8C]" aria-hidden="true" />
            <span>
              {trip.origin} to {trip.destination}
            </span>
          </p>
        </div>
      </div>

      <Link href={`/trips/${trip.id}`} className="block p-5 pt-4">
        <div className="grid grid-cols-3 gap-2 border-t border-slate-100 pt-3.5 text-xs text-[#64748B]">
          <div className="flex items-center gap-1.5">
            <Calendar className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{trip.duration_days} days</span>
          </div>
          <div className="flex items-center gap-1.5">
            <Users className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>{trip.num_travellers} travellers</span>
          </div>
          <div className="text-right font-semibold text-[#102A43]">
            {formatMinorCurrency(trip.total_budget_minor, trip.currency)}
          </div>
        </div>

        <div className="mt-3 flex items-center justify-between text-xs text-[#64748B]">
          <span>{formatDateRange(trip.start_date, trip.end_date)}</span>
          <span className="inline-flex items-center gap-1 font-semibold text-[#087F8C]">
            Open trip <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
          </span>
        </div>
      </Link>

      {/* RENAME MODAL */}
      {renameOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby={`rename-title-${trip.id}`}
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-xs"
        >
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
            <h3 id={`rename-title-${trip.id}`} className="font-display text-lg font-bold text-[#102A43]">
              Rename trip
            </h3>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (nextTitle.trim()) renameMutation.mutate(nextTitle);
              }}
              className="mt-4 space-y-4"
            >
              <input
                type="text"
                value={nextTitle}
                onChange={(e) => setNextTitle(e.target.value)}
                aria-label="New trip name"
                maxLength={200}
                required
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
              />
              <div className="flex justify-end gap-2">
                <SecondaryButton type="button" onClick={() => setRenameOpen(false)}>
                  Cancel
                </SecondaryButton>
                <PrimaryButton
                  type="submit"
                  isLoading={renameMutation.isPending}
                  disabled={!nextTitle.trim()}
                >
                  Save name
                </PrimaryButton>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* DELETE CONFIRMATION DIALOG */}
      <ConfirmationDialog
        open={deleteConfirmOpen}
        title="Delete trip?"
        description={`This will permanently delete "${trip.title}" and all its itinerary versions, simulations, and decision logs.`}
        confirmLabel="Delete trip"
        onConfirm={() => deleteMutation.mutate()}
        onCancel={() => setDeleteConfirmOpen(false)}
      />
    </div>
  );
}

export function DestinationCard({
  title,
  subtitle,
  imageSrc,
  imageAlt,
  badge,
  onClick,
}: {
  title: string;
  subtitle: string;
  imageSrc: string;
  imageAlt: string;
  badge?: string;
  onClick?: () => void;
}) {
  return (
    <div
      onClick={onClick}
      className={`overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs ${
        onClick ? "cursor-pointer transition-shadow hover:shadow-md" : ""
      }`}
    >
      <div className="relative h-48 w-full overflow-hidden bg-slate-100">
        <img src={imageSrc} alt={imageAlt} className="h-full w-full object-cover" />
        {badge && (
          <span className="absolute left-3 top-3 rounded-lg bg-[#102A43]/85 px-2.5 py-1 text-xs font-semibold text-white backdrop-blur-xs">
            {badge}
          </span>
        )}
      </div>
      <div className="p-4">
        <h3 className="font-display text-base font-bold text-[#102A43]">{title}</h3>
        <p className="mt-1 text-sm text-[#64748B]">{subtitle}</p>
      </div>
    </div>
  );
}

export function FormField({
  id,
  label,
  error,
  hint,
  children,
}: {
  id: string;
  label: string;
  error?: string;
  hint?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-semibold text-[#102A43]">
        {label}
      </label>
      {children}
      {hint && !error && <p className="text-xs text-[#64748B]">{hint}</p>}
      {error && (
        <p role="alert" className="text-xs font-medium text-[#EF4444]">
          {error}
        </p>
      )}
    </div>
  );
}

export function DateRangePicker({
  startDate,
  endDate,
  onStartChange,
  onEndChange,
  startError,
  endError,
}: {
  startDate: string;
  endDate: string;
  onStartChange: (val: string) => void;
  onEndChange: (val: string) => void;
  startError?: string;
  endError?: string;
}) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <FormField id="start-date" label="Start date" error={startError}>
        <input
          id="start-date"
          type="date"
          value={startDate}
          onChange={(e) => onStartChange(e.target.value)}
          className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
        />
      </FormField>
      <FormField id="end-date" label="End date" error={endError}>
        <input
          id="end-date"
          type="date"
          value={endDate}
          onChange={(e) => onEndChange(e.target.value)}
          className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
        />
      </FormField>
    </div>
  );
}

export function TravellerCounter({
  value,
  onChange,
  min = 1,
  max = 50,
  error,
}: {
  value: number;
  onChange: (next: number) => void;
  min?: number;
  max?: number;
  error?: string;
}) {
  return (
    <FormField id="traveller-counter" label="Number of travellers" error={error}>
      <div className="flex items-center justify-between rounded-xl border border-slate-300 bg-white px-4 py-2">
        <span className="text-sm text-[#64748B]">Group size</span>
        <div className="flex items-center gap-3">
          <button
            type="button"
            aria-label="Decrease travellers"
            disabled={value <= min}
            onClick={() => onChange(Math.max(min, value - 1))}
            className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-[#102A43] hover:bg-slate-50 disabled:opacity-40"
          >
            <Minus className="h-4 w-4" />
          </button>
          <span className="w-8 text-center font-display text-base font-bold text-[#102A43]">{value}</span>
          <button
            type="button"
            aria-label="Increase travellers"
            disabled={value >= max}
            onClick={() => onChange(Math.min(max, value + 1))}
            className="flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 text-[#102A43] hover:bg-slate-50 disabled:opacity-40"
          >
            <Plus className="h-4 w-4" />
          </button>
        </div>
      </div>
    </FormField>
  );
}

export function InterestCard({
  label,
  description,
  icon,
  selected,
  onToggle,
}: {
  label: string;
  description: string;
  icon: React.ReactNode;
  selected: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={selected}
      onClick={onToggle}
      className={`flex items-start justify-between rounded-2xl border p-4 text-left transition-all ${
        selected
          ? "border-[#087F8C] bg-[#E6F4F5]/60 shadow-xs"
          : "border-slate-200 bg-white hover:border-slate-300"
      }`}
    >
      <div className="flex items-start gap-3">
        <div
          className={`mt-0.5 rounded-xl p-2 ${
            selected ? "bg-[#087F8C] text-white" : "bg-slate-100 text-[#102A43]"
          }`}
        >
          {icon}
        </div>
        <div>
          <p className="font-display text-sm font-bold text-[#102A43]">{label}</p>
          <p className="mt-0.5 text-xs text-[#64748B]">{description}</p>
        </div>
      </div>
      <div
        className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border ${
          selected ? "border-[#087F8C] bg-[#087F8C] text-white" : "border-slate-300 bg-white"
        }`}
      >
        {selected && <Check className="h-3 w-3" />}
      </div>
    </button>
  );
}

export function BudgetInput({
  amount,
  currency,
  onAmountChange,
  onCurrencyChange,
  error,
}: {
  amount: string;
  currency: string;
  onAmountChange: (val: string) => void;
  onCurrencyChange: (val: string) => void;
  error?: string;
}) {
  return (
    <FormField
      id="budget-amount"
      label="Total group budget"
      error={error}
      hint="Converted deterministically to integer minor units for exact financial tracking."
    >
      <div className="flex gap-2">
        <select
          aria-label="Currency"
          value={currency}
          onChange={(e) => onCurrencyChange(e.target.value)}
          className="rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-sm font-semibold text-[#102A43] focus:border-[#087F8C] focus:outline-none"
        >
          <option value="INR">INR (₹)</option>
          <option value="USD">USD ($)</option>
          <option value="EUR">EUR (€)</option>
        </select>
        <input
          id="budget-amount"
          type="text"
          inputMode="decimal"
          value={amount}
          onChange={(e) => onAmountChange(e.target.value)}
          placeholder="37500"
          className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-[#102A43] focus:border-[#087F8C] focus:outline-none"
        />
      </div>
    </FormField>
  );
}

export function ProgressStepper({
  steps,
  currentStep,
}: {
  steps: string[];
  currentStep: number;
}) {
  return (
    <nav aria-label="Wizard progress" className="mb-8">
      <ol className="grid grid-cols-3 gap-2 sm:grid-cols-6">
        {steps.map((label, idx) => {
          const isActive = idx === currentStep;
          const isDone = idx < currentStep;
          return (
            <li key={label} className="flex flex-col gap-1.5">
              <div
                className={`h-1.5 w-full rounded-full transition-colors ${
                  isDone ? "bg-[#10B981]" : isActive ? "bg-[#087F8C]" : "bg-slate-200"
                }`}
              />
              <span
                className={`text-xs font-medium ${
                  isActive ? "text-[#102A43] font-semibold" : isDone ? "text-[#065F46]" : "text-[#64748B]"
                }`}
              >
                {idx + 1}. {label}
              </span>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
