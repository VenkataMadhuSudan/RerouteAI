"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Menu, X } from "lucide-react";
import { BrandLogo } from "./BrandLogo";
import { PrimaryButton, SecondaryButton } from "./Buttons";

export function ResponsiveContainer({
  children,
  className = "",
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return <div className={`mx-auto w-full max-w-7xl px-4 sm:px-6 lg:px-8 ${className}`}>{children}</div>;
}

const NAV_LINKS = [
  { href: "/#how-it-works", label: "How it works" },
  { href: "/#capabilities", label: "Features" },
  { href: "/#my-trips", label: "My trips" },
];

export function MobileNavigation({
  open,
  onClose,
  onExploreDemo,
  isDemoLoading,
}: {
  open: boolean;
  onClose: () => void;
  onExploreDemo?: () => void;
  isDemoLoading?: boolean;
}) {
  if (!open) return null;
  return (
    <div className="border-t border-slate-200 bg-white px-4 py-4 md:hidden">
      <nav aria-label="Mobile navigation" className="flex flex-col gap-3">
        {NAV_LINKS.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            onClick={onClose}
            className="rounded-lg px-3 py-2 text-sm font-medium text-[#102A43] hover:bg-slate-50"
          >
            {item.label}
          </Link>
        ))}
        <div className="mt-2 flex flex-col gap-2 border-t border-slate-100 pt-3">
          {onExploreDemo && (
            <SecondaryButton onClick={() => { onClose(); onExploreDemo(); }} isLoading={isDemoLoading} className="w-full">
              Explore demo
            </SecondaryButton>
          )}
          <Link href="/new" onClick={onClose} className="w-full">
            <PrimaryButton className="w-full">Plan a trip</PrimaryButton>
          </Link>
        </div>
      </nav>
    </div>
  );
}

export function MainNavigation({
  onExploreDemo,
  isDemoLoading,
}: {
  onExploreDemo?: () => void;
  isDemoLoading?: boolean;
}) {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/95 backdrop-blur-sm">
      <ResponsiveContainer className="flex h-16 items-center justify-between">
        <BrandLogo />
        <nav aria-label="Primary navigation" className="hidden items-center gap-7 md:flex">
          {NAV_LINKS.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="text-sm font-medium text-[#64748B] transition-colors hover:text-[#102A43]"
            >
              {item.label}
            </Link>
          ))}
        </nav>
        <div className="hidden items-center gap-3 md:flex">
          {onExploreDemo && (
            <SecondaryButton onClick={onExploreDemo} isLoading={isDemoLoading}>
              Explore demo
            </SecondaryButton>
          )}
          <Link href="/new">
            <PrimaryButton>Plan a trip</PrimaryButton>
          </Link>
        </div>
        <button
          type="button"
          aria-label={mobileOpen ? "Close menu" : "Open menu"}
          aria-expanded={mobileOpen}
          onClick={() => setMobileOpen((prev) => !prev)}
          className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-slate-200 text-[#102A43] md:hidden"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </ResponsiveContainer>
      <MobileNavigation
        open={mobileOpen}
        onClose={() => setMobileOpen(false)}
        onExploreDemo={onExploreDemo}
        isDemoLoading={isDemoLoading}
      />
    </header>
  );
}

export function AppShell({
  children,
  onExploreDemo,
  isDemoLoading,
}: {
  children: React.ReactNode;
  onExploreDemo?: () => void;
  isDemoLoading?: boolean;
}) {
  return (
    <div className="flex min-h-screen flex-col bg-[#F8FAF9] text-[#102A43]">
      <MainNavigation onExploreDemo={onExploreDemo} isDemoLoading={isDemoLoading} />
      <main className="flex-1">{children}</main>
      <footer className="border-t border-slate-200 bg-white py-10">
        <ResponsiveContainer className="flex flex-col justify-between gap-6 sm:flex-row sm:items-center">
          <div>
            <BrandLogo showTagline />
            <p className="mt-2 text-xs text-[#64748B]">
              Single-workspace demonstration build for the Product Space Agentic AI Hackathon.
            </p>
          </div>
          <div className="flex flex-wrap gap-6 text-sm text-[#64748B]">
            <Link href="/#how-it-works" className="hover:text-[#102A43]">
              How it works
            </Link>
            <Link href="/#my-trips" className="hover:text-[#102A43]">
              My trips
            </Link>
            <Link href="/new" className="hover:text-[#102A43]">
              Plan a trip
            </Link>
          </div>
        </ResponsiveContainer>
      </footer>
    </div>
  );
}
