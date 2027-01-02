"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { LocateFixed, MapPinOff } from "lucide-react";
import type { ItineraryComparisonDiff, ScheduledActivity } from "@/lib/types";
import { formatMinutesToTime } from "@/lib/currency";
import { StatusBadge } from "@/components/ui/Badges";

export function ComparisonMapView({
  originalActivities,
  revisedActivities,
  comparison,
  selectedActivityId,
  onSelectActivity,
}: {
  originalActivities: ScheduledActivity[];
  revisedActivities: ScheduledActivity[];
  comparison: ItineraryComparisonDiff;
  selectedActivityId?: string | null;
  onSelectActivity?: (activityId: string) => void;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<import("leaflet").Map | null>(null);
  const layerGroupRef = useRef<import("leaflet").LayerGroup | null>(null);
  const markersByIdRef = useRef<Map<string, import("leaflet").Marker>>(new Map());
  const resizeObserverRef = useRef<ResizeObserver | null>(null);

  const [showOriginal, setShowOriginal] = useState(true);
  const [showProposed, setShowProposed] = useState(true);
  const [tileError, setTileError] = useState(false);

  const mappableOrig = useMemo(
    () => originalActivities.filter((a) => a.lat !== 0 && a.lon !== 0),
    [originalActivities],
  );
  const mappableRev = useMemo(
    () => revisedActivities.filter((a) => a.lat !== 0 && a.lon !== 0),
    [revisedActivities],
  );

  const fitBounds = () => {
    const map = mapRef.current;
    const pts = [...(showOriginal ? mappableOrig : []), ...(showProposed ? mappableRev : [])];
    if (!map || pts.length === 0) return;
    import("leaflet").then((L) => {
      const bounds = L.latLngBounds(pts.map((a) => [a.lat, a.lon]));
      if (bounds.isValid()) {
        map.fitBounds(bounds, { padding: [36, 36], maxZoom: 13 });
      }
    });
  };

  useEffect(() => {
    let cancelled = false;

    async function init() {
      if (!containerRef.current || mapRef.current) return;
      const L = await import("leaflet");
      if (cancelled || !containerRef.current) return;

      if (!document.getElementById("leaflet-css")) {
        const link = document.createElement("link");
        link.id = "leaflet-css";
        link.rel = "stylesheet";
        link.href = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
        document.head.appendChild(link);
      }

      const map = L.map(containerRef.current, {
        center: [9.9312, 76.2673],
        zoom: 8,
        zoomControl: true,
      });

      const tiles = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        maxZoom: 18,
      });
      tiles.on("tileerror", () => setTileError(true));
      tiles.addTo(map);

      layerGroupRef.current = L.layerGroup().addTo(map);
      mapRef.current = map;

      if (typeof ResizeObserver !== "undefined" && containerRef.current) {
        const ro = new ResizeObserver(() => map.invalidateSize());
        ro.observe(containerRef.current);
        resizeObserverRef.current = ro;
      }
    }

    init();

    return () => {
      cancelled = true;
      resizeObserverRef.current?.disconnect();
      resizeObserverRef.current = null;
      if (mapRef.current) {
        mapRef.current.remove();
        mapRef.current = null;
        layerGroupRef.current = null;
      }
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function render() {
      const map = mapRef.current;
      const group = layerGroupRef.current;
      if (!map || !group) return;
      const L = await import("leaflet");
      if (cancelled) return;

      group.clearLayers();
      markersByIdRef.current.clear();

      const removedSet = new Set(comparison.activities_removed);
      const rescheduledSet = new Set(
        comparison.activities_rescheduled.map((r) => String(r.activity_id || "")),
      );
      const replacedNewSet = new Set(
        comparison.activities_replaced.map((r) => String(r.replacement_id || "")),
      );
      const addedSet = new Set(comparison.activities_added);

      if (showOriginal && mappableOrig.length > 1) {
        L.polyline(
          mappableOrig.map((a) => [a.lat, a.lon] as [number, number]),
          { color: "#64748B", weight: 2, dashArray: "4 6", opacity: 0.7 },
        ).addTo(group);
      }

      if (showProposed && mappableRev.length > 1) {
        L.polyline(
          mappableRev.map((a) => [a.lat, a.lon] as [number, number]),
          { color: "#087F8C", weight: 3, dashArray: "6 6", opacity: 0.9 },
        ).addTo(group);
      }

      if (showOriginal) {
        mappableOrig.forEach((act) => {
          const id = act.activity_id || act.name;
          if (!removedSet.has(id) && showProposed && mappableRev.some((r) => (r.activity_id || r.name) === id)) {
            return;
          }
          const isRemoved = removedSet.has(id);
          const color = isRemoved ? "#EF4444" : "#64748B";
          const marker = L.marker([act.lat, act.lon], {
            icon: L.divIcon({
              className: "",
              html: `<div style="width:24px;height:24px;border-radius:9999px;background:${color};color:#fff;border:2px solid #fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:11px;box-shadow:0 2px 6px rgba(0,0,0,.25);">${isRemoved ? "✕" : "•"}</div>`,
              iconSize: [24, 24],
              iconAnchor: [12, 12],
            }),
          });
          marker.bindPopup(
            `<strong>${act.name}</strong><br/>${isRemoved ? "Removed" : "Original"} • Day ${act.day_index + 1}`,
          );
          marker.on("click", () => id && onSelectActivity?.(id));
          marker.addTo(group);
          if (id) markersByIdRef.current.set(id, marker);
        });
      }

      if (showProposed) {
        mappableRev.forEach((act, idx) => {
          const id = act.activity_id || act.name;
          let color = "#10B981";
          let statusLabel = "Preserved";
          if (rescheduledSet.has(id)) {
            color = "#F59E0B";
            statusLabel = "Rescheduled";
          } else if (replacedNewSet.has(id)) {
            color = "#7C3AED";
            statusLabel = "Replacement";
          } else if (addedSet.has(id)) {
            color = "#2563EB";
            statusLabel = "Added";
          }
          const isSelected = selectedActivityId === id;
          const marker = L.marker([act.lat, act.lon], {
            icon: L.divIcon({
              className: "",
              html: `<div style="width:${isSelected ? 32 : 26}px;height:${isSelected ? 32 : 26}px;border-radius:9999px;background:${color};color:#fff;border:2px solid #fff;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:11px;box-shadow:0 2px 8px rgba(0,0,0,.3);">${idx + 1}</div>`,
              iconSize: [isSelected ? 32 : 26, isSelected ? 32 : 26],
              iconAnchor: [isSelected ? 16 : 13, isSelected ? 16 : 13],
            }),
          });
          marker.bindPopup(
            `<strong>${act.name}</strong><br/>${statusLabel} • Day ${act.day_index + 1} (${formatMinutesToTime(act.start_min)})`,
          );
          marker.on("click", () => id && onSelectActivity?.(id));
          marker.addTo(group);
          if (id) markersByIdRef.current.set(id, marker);
        });
      }

      const pts = [...(showOriginal ? mappableOrig : []), ...(showProposed ? mappableRev : [])];
      if (pts.length > 0) {
        const bounds = L.latLngBounds(pts.map((a) => [a.lat, a.lon]));
        if (bounds.isValid()) {
          map.fitBounds(bounds, { padding: [36, 36], maxZoom: 13 });
        }
      }
    }

    render();
    return () => {
      cancelled = true;
    };
  }, [mappableOrig, mappableRev, comparison, showOriginal, showProposed, selectedActivityId, onSelectActivity]);

  useEffect(() => {
    if (!selectedActivityId || !mapRef.current) return;
    const marker = markersByIdRef.current.get(selectedActivityId);
    if (marker) {
      mapRef.current.panTo(marker.getLatLng(), { animate: true });
      marker.openPopup();
    }
  }, [selectedActivityId]);

  if (mappableOrig.length === 0 && mappableRev.length === 0) {
    return (
      <div className="flex h-64 flex-col items-center justify-center rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-[#64748B]">
        <MapPinOff className="h-6 w-6 text-[#64748B]" aria-hidden="true" />
        <p className="mt-2 font-semibold text-[#102A43]">No map coordinates available</p>
        <p className="mt-1 text-xs">Comparison details remain available above.</p>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-display text-xs font-bold text-[#102A43]">Route comparison</span>
          <StatusBadge label="Approx. straight-line path" tone="warning" />
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <button
            type="button"
            onClick={() => setShowOriginal((v) => !v)}
            aria-pressed={showOriginal}
            className={`rounded-lg border px-2.5 py-1 font-semibold ${
              showOriginal ? "border-slate-400 bg-slate-100 text-[#102A43]" : "border-slate-200 text-[#64748B]"
            }`}
          >
            Original route
          </button>
          <button
            type="button"
            onClick={() => setShowProposed((v) => !v)}
            aria-pressed={showProposed}
            className={`rounded-lg border px-2.5 py-1 font-semibold ${
              showProposed ? "border-[#087F8C] bg-[#E6F4F5] text-[#087F8C]" : "border-slate-200 text-[#64748B]"
            }`}
          >
            Proposed route
          </button>
          <button
            type="button"
            onClick={fitBounds}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 font-semibold text-[#102A43] hover:bg-slate-50"
          >
            <LocateFixed className="h-3.5 w-3.5 text-[#087F8C]" aria-hidden="true" />
            Fit bounds
          </button>
        </div>
      </div>

      {tileError && (
        <div className="border-b border-amber-200 bg-[#FFFBEB] px-4 py-2 text-xs text-[#92400E]">
          Map background tiles could not load. Route markers remain visible.
        </div>
      )}

      <div ref={containerRef} className="h-[340px] w-full" aria-label="Before and after route map" />
    </div>
  );
}
