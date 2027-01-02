"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import { LocateFixed, MapPinOff } from "lucide-react";
import type { Booking, DayRoutePlan, ScheduledActivity } from "@/lib/types";
import { formatMinutesToTime } from "@/lib/currency";
import { StatusBadge } from "@/components/ui/Badges";

interface MapProps {
  activities: ScheduledActivity[];
  stays: Booking[];
  selectedDay: number | "all";
  selectedActivityKey: string | null;
  onSelectActivity: (act: ScheduledActivity, key: string) => void;
  routePlans?: DayRoutePlan[];
  isPreview?: boolean;
}

const DAY_COLORS = ["#087F8C", "#102A43", "#10B981", "#F59E0B", "#6366F1"];

export default function InteractiveMap({
  activities,
  stays,
  selectedDay,
  selectedActivityKey,
  onSelectActivity,
  routePlans = [],
  isPreview = false,
}: MapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<import("leaflet").Map | null>(null);
  const layerGroupRef = useRef<import("leaflet").LayerGroup | null>(null);
  const markersByKeyRef = useRef<Map<string, import("leaflet").Marker>>(new Map());
  const resizeObserverRef = useRef<ResizeObserver | null>(null);
  const [tileError, setTileError] = useState(false);

  const visibleActivities = useMemo(() => {
    return activities
      .map((act, idx) => ({
        act,
        key: `${act.day_index}-${act.activity_id || act.name}-${idx}`,
      }))
      .filter(({ act }) => selectedDay === "all" || act.day_index === selectedDay)
      .filter(({ act }) => act.lat !== 0 && act.lon !== 0);
  }, [activities, selectedDay]);

  const mappableStays = useMemo(
    () => stays.filter((s) => typeof s.cost_minor === "number"),
    [stays],
  );

  const fitAllBounds = () => {
    const map = mapRef.current;
    if (!map || visibleActivities.length === 0) return;
    import("leaflet").then((L) => {
      const bounds = L.latLngBounds(visibleActivities.map(({ act }) => [act.lat, act.lon]));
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

      // Load Leaflet CSS via stylesheet link if not present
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
        const ro = new ResizeObserver(() => {
          map.invalidateSize();
        });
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
    async function renderMarkers() {
      const map = mapRef.current;
      const group = layerGroupRef.current;
      if (!map || !group) return;
      const L = await import("leaflet");
      if (cancelled) return;

      group.clearLayers();
      markersByKeyRef.current.clear();

      if (visibleActivities.length === 0) return;

      const byDay = new Map<number, Array<{ act: ScheduledActivity; key: string }>>();
      visibleActivities.forEach((item) => {
        const arr = byDay.get(item.act.day_index) || [];
        arr.push(item);
        byDay.set(item.act.day_index, arr);
      });

      let orderCounter = 1;
      byDay.forEach((dayItems, dayIdx) => {
        const color = DAY_COLORS[dayIdx % DAY_COLORS.length];
        const ordered = [...dayItems].sort((a, b) => a.act.start_min - b.act.start_min);

        const dayPlan = !isPreview ? routePlans.find((p) => p.day_index === dayIdx) : undefined;
        if (dayPlan && dayPlan.segments.length > 0) {
          dayPlan.segments.forEach((seg) => {
            if (seg.geometry_coords.length >= 2) {
              const isRoad = seg.route_type === "road_route";
              const poly = L.polyline(seg.geometry_coords, {
                color,
                weight: isRoad ? 3.5 : 2.5,
                opacity: isRoad ? 0.9 : 0.7,
                dashArray: isRoad ? undefined : "6, 6",
              }).addTo(group);
              poly.bindPopup(
                `<div style="font-family:Inter,sans-serif;font-size:12px;">
                  <strong>${seg.origin_name} → ${seg.dest_name}</strong><br/>
                  <span>${isRoad ? "OSRM road route" : "Estimated connection"}: ${
                    seg.distance_km ?? "?"
                  } km • ${seg.duration_min ?? "?"} min</span>
                </div>`,
              );
            }
          });
        } else if (ordered.length > 1) {
          L.polyline(
            ordered.map((x) => [x.act.lat, x.act.lon] as [number, number]),
            {
              color,
              weight: 2.5,
              opacity: 0.75,
              dashArray: "6, 6",
            },
          ).addTo(group);
        }

        ordered.forEach(({ act, key }) => {
          const isSelected = key === selectedActivityKey;
          const num = orderCounter++;
          const icon = L.divIcon({
            className: "reroute-map-pin",
            html: `<div style="width:${isSelected ? 32 : 26}px;height:${
              isSelected ? 32 : 26
            }px;border-radius:9999px;background:${
              isSelected ? "#10B981" : color
            };color:#fff;font-weight:700;font-size:12px;display:flex;align-items:center;justify-content:center;border:2px solid #fff;box-shadow:0 2px 6px rgba(16,42,67,0.35);">${num}</div>`,
            iconSize: [isSelected ? 32 : 26, isSelected ? 32 : 26],
            iconAnchor: [isSelected ? 16 : 13, isSelected ? 16 : 13],
          });

          const marker = L.marker([act.lat, act.lon], { icon }).addTo(group);
          marker.bindPopup(
            `<div style="font-family:Inter,sans-serif;min-width:170px;">
              <strong style="color:#102A43;">${act.name}</strong><br/>
              <span style="color:#64748B;font-size:12px;">Day ${act.day_index + 1} • ${formatMinutesToTime(
                act.start_min,
              )}</span>
            </div>`,
          );
          marker.on("click", () => onSelectActivity(act, key));
          markersByKeyRef.current.set(key, marker);
        });
      });

      if (selectedActivityKey && markersByKeyRef.current.has(selectedActivityKey)) {
        const m = markersByKeyRef.current.get(selectedActivityKey)!;
        map.panTo(m.getLatLng(), { animate: true });
        m.openPopup();
      } else {
        const bounds = L.latLngBounds(visibleActivities.map(({ act }) => [act.lat, act.lon]));
        if (bounds.isValid()) {
          map.fitBounds(bounds, { padding: [36, 36], maxZoom: 13 });
        }
      }
    }

    renderMarkers();
    return () => {
      cancelled = true;
    };
  }, [visibleActivities, selectedActivityKey, onSelectActivity, mappableStays, routePlans, isPreview]);

  const visiblePlans =
    !isPreview && routePlans.length > 0
      ? routePlans.filter((p) => selectedDay === "all" || p.day_index === selectedDay)
      : [];
  const hasVerifiedRoad = visiblePlans.some((p) => p.has_verified_road_geometry);
  const hasEstimatedFallback =
    isPreview || visiblePlans.length === 0 || visiblePlans.some((p) => p.has_estimated_fallback);

  if (visibleActivities.length === 0) {
    return (
      <div className="flex h-[380px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white p-6 text-center">
        <MapPinOff className="h-7 w-7 text-slate-400" aria-hidden="true" />
        <p className="mt-2 font-display text-sm font-bold text-[#102A43]">No mapped coordinates</p>
        <p className="mt-1 max-w-xs text-xs text-[#64748B]">
          Add or generate activities with coordinates to visualize your route on the map.
        </p>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-[#F8FAF9] px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-display text-xs font-bold text-[#102A43]">
            {isPreview ? "Suggested route preview" : "Trip route map"}
          </span>
          {hasVerifiedRoad && <StatusBadge label="Road route (OSRM)" tone="success" />}
          {hasEstimatedFallback && (
            <StatusBadge label="Approx. straight-line path" tone="warning" />
          )}
        </div>
        <button
          type="button"
          onClick={fitAllBounds}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-semibold text-[#102A43] hover:bg-slate-50"
        >
          <LocateFixed className="h-3.5 w-3.5 text-[#087F8C]" aria-hidden="true" />
          Recenter
        </button>
      </div>

      {tileError && (
        <div className="bg-[#FFFBEB] px-4 py-2 text-xs text-[#92400E]">
          Map tiles could not load from OpenStreetMap; activity pins and timeline remain fully usable.
        </div>
      )}

      <div
        ref={containerRef}
        className="h-[400px] w-full bg-slate-100 lg:h-[520px]"
        aria-label="Interactive trip route map"
      />
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 bg-white px-4 py-2 text-[11px] text-[#64748B]">
        <span>
          {hasVerifiedRoad
            ? "Solid lines show OSRM road routes; dashed lines show estimated connections."
            : "Dashed lines show approximate straight-line sequence connections (not verified road directions)."}
        </span>
        {hasVerifiedRoad && <span>Routing by OSRM / OpenStreetMap</span>}
      </div>
    </div>
  );
}
