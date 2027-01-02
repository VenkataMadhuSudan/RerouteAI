import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const FRONTEND_URL = "http://127.0.0.1:3000";
const API_URL = "http://127.0.0.1:8000/api/v1";
const OUT_DIR = path.resolve(process.cwd(), "..", "docs", "screenshots", "phase_5_1");
fs.mkdirSync(OUT_DIR, { recursive: true });

async function apiJson(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) throw new Error(`API ${res.status} ${url}: ${await res.text()}`);
  return res.json();
}

async function waitNoSkeletons(page) {
  await page.waitForFunction(() => document.querySelectorAll(".animate-pulse").length === 0, {
    timeout: 20000,
  });
}

async function run() {
  const trips = await apiJson(`${API_URL}/trips`);
  const demoTrip = trips.find((t) => t.is_demo);
  if (!demoTrip) throw new Error("Canonical Kerala demo trip not found");
  const demoId = demoTrip.id;

  // Create isolated near-term disposable trip (tomorrow + 3 days) for live Open-Meteo forecast screenshot
  const tomorrow = new Date(Date.now() + 86400000);
  const endDay = new Date(Date.now() + 4 * 86400000);
  const iso = (d) => d.toISOString().slice(0, 10);

  const nearTrip = await apiJson(`${API_URL}/trips`, {
    method: "POST",
    body: JSON.stringify({
      title: "Phase 5.1 Near-Term Weather QA",
      origin: "Hyderabad",
      destination: "Kerala",
      start_date: iso(tomorrow),
      end_date: iso(endDay),
      num_travellers: 2,
      total_budget_minor: 2500000,
      currency: "INR",
      preferences: {
        transport_preference: "train",
        accommodation_tier: "budget",
        interests: ["nature", "beaches"],
        pace: "moderate",
      },
    }),
  });
  const nearId = nearTrip.id;
  const browser = await chromium.launch({ headless: true });

  try {
    const optRes = await apiJson(`${API_URL}/trips/${nearId}/optimize`, {
      method: "POST",
      body: JSON.stringify({ mode: "initial", pace: "moderate", create_proposal: true }),
    });
    if (optRes.proposal_id) {
      await apiJson(`${API_URL}/trips/${nearId}/proposals/${optRes.proposal_id}/approve`, {
        method: "POST",
      });
    }

    const context = await browser.newContext({ viewport: { width: 1366, height: 768 } });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (err) => errors.push(`PAGEERROR: ${err.message}`));
    page.on("console", (msg) => {
      if (msg.type() === "error") errors.push(`CONSOLE_ERROR: ${msg.text()}`);
    });

    // 1. Canonical demo: Unsupported future forecast (Feb 2027)
    await page.goto(`${FRONTEND_URL}/trips/${demoId}`, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("text=Forecast unavailable yet", { timeout: 20000 });
    await waitNoSkeletons(page);
    await page.waitForTimeout(400);
    await page.screenshot({
      path: path.join(OUT_DIR, "01_unsupported_future_forecast_1366.png"),
      fullPage: false,
    });

    // 2. Interactive road route (OSRM)
    await page.getByRole("button", { name: "Itinerary & Map" }).click();
    await page.waitForSelector(".leaflet-marker-icon", { timeout: 15000 });
    await page.waitForSelector("text=Road route (OSRM)", { timeout: 15000 }).catch(() => {});
    await page.waitForTimeout(700);
    await page.screenshot({
      path: path.join(OUT_DIR, "02_interactive_road_route_1366.png"),
      fullPage: false,
    });

    // 3. Day-specific route (Day 2)
    await page.getByRole("tab", { name: /Day 2/i }).click();
    await page.waitForTimeout(700);
    await page.screenshot({
      path: path.join(OUT_DIR, "03_day_specific_route_1366.png"),
      fullPage: false,
    });

    // 4. AI weather conversation on canonical demo (horizon awareness)
    await page.getByRole("button", { name: "Overview" }).click();
    await page.getByRole("button", { name: /ai assistant/i }).first().click();
    await page.getByRole("button", { name: "Start new conversation" }).click();
    await page.getByLabel("Message travel assistant").fill("What is the weather forecast for Day 2?");
    await page.getByRole("button", { name: "Send message" }).click();
    await page.waitForSelector("text=How I checked this", { timeout: 30000 });
    await page.waitForTimeout(500);
    await page.screenshot({
      path: path.join(OUT_DIR, "04_ai_weather_conversation_1366.png"),
      fullPage: false,
    });

    // 5. Near-term disposable trip: Live Open-Meteo forecast strip
    await page.getByRole("button", { name: /close assistant/i }).first().click();
    await page.goto(`${FRONTEND_URL}/trips/${nearId}`, { waitUntil: "domcontentloaded" });
    await page.waitForSelector("text=Live forecast", { timeout: 20000 });
    await waitNoSkeletons(page);
    await page.waitForTimeout(500);
    await page.screenshot({
      path: path.join(OUT_DIR, "05_near_term_forecast_and_advisory_1366.png"),
      fullPage: false,
    });

    // 6. Mobile weather & map (390x844)
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(400);
    const mobileOverflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    console.log(`MOBILE_390 overflow=${mobileOverflow}`);
    await page.screenshot({
      path: path.join(OUT_DIR, "06_mobile_weather_and_map_390.png"),
      fullPage: false,
    });

    console.log(`ERRORS_COUNT=${errors.length}`);
    if (errors.length > 0) console.log(errors.join("\n"));
    if (errors.length > 0 || mobileOverflow) process.exit(1);
  } finally {
    await browser.close();
    await fetch(`${API_URL}/trips/${nearId}`, { method: "DELETE" }).catch(() => {});
    console.log(`DISPOSABLE_NEAR_TERM_CLEANED=${nearId}`);
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
