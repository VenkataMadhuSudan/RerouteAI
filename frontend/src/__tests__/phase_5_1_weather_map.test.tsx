import React from "react";
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { WeatherStripCard } from "@/components/workspace/WeatherStripCard";
import type { TripWeatherReport } from "@/lib/types";

describe("Phase 5.1 WeatherStripCard", () => {
  it("renders honest empty state when trip is outside forecast horizon", () => {
    const report: TripWeatherReport = {
      trip_id: "t-demo",
      destination: "Kerala",
      horizon_status: "outside_forecast_horizon",
      horizon_message: "Weather forecasts for this trip aren't available yet. Check again closer to your travel dates.",
      provider: "open_meteo",
      retrieved_at: "2027-01-02T00:00:00Z",
      cached: false,
      fallback_used: false,
      attribution: "Weather data by Open-Meteo.com (CC BY 4.0)",
      limitations: [],
      daily_forecasts: [],
      advisories: [],
    };

    render(<WeatherStripCard weather={report} tripId="t-demo" />);
    expect(screen.getByText(/Forecast unavailable yet/i)).toBeInTheDocument();
    expect(screen.getByText(/aren't available yet/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /simulate weather in what-if lab/i })).toBeInTheDocument();
  });

  it("renders live forecast strip and high-concern outdoor advisory", () => {
    const report: TripWeatherReport = {
      trip_id: "t-near",
      destination: "Kerala",
      horizon_status: "available_forecast",
      provider: "open_meteo",
      retrieved_at: "2027-01-02T00:00:00Z",
      cached: false,
      fallback_used: false,
      attribution: "Weather data by Open-Meteo.com (CC BY 4.0)",
      limitations: [],
      daily_forecasts: [
        {
          date: "2027-01-03",
          temp_max_c: 29.4,
          temp_min_c: 23.1,
          precipitation_prob_pct: 85,
          precipitation_mm: 18.2,
          wind_speed_max_kmh: 22,
          weather_code: 65,
          condition_label: "Heavy rain",
          is_severe_rain: true,
        },
      ],
      advisories: [
        {
          activity_id: "a1",
          activity_name: "Munnar Tea Trail",
          day_index: 0,
          date: "2027-01-03",
          is_outdoor: true,
          weather_sensitive: true,
          concern_level: "high_concern",
          advisory_summary: "High weather concern (85% rain probability).",
          horizon_status: "available_forecast",
          provenance: "live",
        },
      ],
    };

    render(<WeatherStripCard weather={report} tripId="t-near" />);
    expect(screen.getByText("Live forecast")).toBeInTheDocument();
    expect(screen.getByText("29°C")).toBeInTheDocument();
    expect(screen.getByText("85% rain")).toBeInTheDocument();
    expect(screen.getByText(/Munnar Tea Trail/i)).toBeInTheDocument();
  });
});
