import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const FRONTEND_URL = process.env.E2E_FRONTEND_URL || "http://127.0.0.1:3001";
const API_URL = process.env.E2E_API_URL || "http://127.0.0.1:8001/api/v1";
const OUT_DIR = path.resolve(process.cwd(), "..", "docs", "screenshots", "phase_5_2");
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
  // FAIL-CLOSED GUARD: Refuse to run if the target backend is NOT an isolated SQLite test DB
  const health = await apiJson(`${API_URL}/health`);
  const dialect = health?.database?.dialect;
  if (dialect !== "sqlite") {
    throw new Error(
      `ABORTED: E2E QA must run against an isolated SQLite DB, got dialect='${dialect}'. Never pollute Neon!`,
    );
  }
  console.log(`Isolated E2E backend verified: dialect=${dialect}`);

  // Seed canonical Kerala demo into isolated SQLite DB
  const seedRes = await apiJson(`${API_URL}/demo/kerala`, { method: "POST" });
  const keralaId = seedRes.trip.id;

  const browser = await chromium.launch({ headless: true });
  const errors = [];

  try {
    const context = await browser.newContext({ viewport: { width: 1366, height: 768 } });
    const page = await context.newPage();
    page.on("pageerror", (err) => errors.push(`PAGEERROR: ${err.message}`));
    page.on("requestfailed", (req) => console.error(`REQ_FAILED: ${req.url()} - ${req.failure()?.errorText}`));
    page.on("console", (msg) => {
      if (msg.type() === "error") errors.push(`CONSOLE_ERROR: ${msg.text()}`);
    });

    // 1. Wizard destination search & verify (Goa)
    await page.goto(`${FRONTEND_URL}/new`, { waitUntil: "networkidle" });
    await waitNoSkeletons(page);
    await page.fill("#destination-input", "Goa");
    await page.getByRole("button", { name: "Verify" }).click();
    await page.waitForSelector("text=Destination verified", { timeout: 20000 });
    await page.screenshot({ path: path.join(OUT_DIR, "01_wizard_destination_verify_1366.png") });

    // Step through wizard to Review & discover activities
    for (let i = 0; i < 5; i += 1) {
      await page.getByRole("button", { name: /continue/i }).click();
    }
    await page.getByRole("button", { name: /discover activities/i }).click();
    await page.waitForSelector('text=Must-visit', { timeout: 15000 });
    await page.screenshot({ path: path.join(OUT_DIR, "02_wizard_discover_activities_1366.png") });

    // Create Goa trip & navigate to workspace
    await page.getByRole("button", { name: /create trip/i }).click();
    await page.waitForURL(/\/trips\/.+/, { timeout: 20000 });
    await waitNoSkeletons(page);
    await page.waitForSelector("text=Goa", { timeout: 15000 });
    await page.screenshot({ path: path.join(OUT_DIR, "03_goa_workspace_neutral_header_1366.png") });

    // Generate & activate Goa itinerary
    await page.getByRole("button", { name: /generate itinerary/i }).click();
    await page.waitForSelector("text=Use this itinerary", { timeout: 25000 });
    await page.screenshot({ path: path.join(OUT_DIR, "04_goa_generated_preview_1366.png") });

    await page.getByRole("button", { name: /use this itinerary/i }).click();
    await page.waitForSelector("text=Itinerary v1", { timeout: 20000 });
    await page.screenshot({ path: path.join(OUT_DIR, "05_goa_active_itinerary_1366.png") });

    // Bookings tab: open add booking form & save a custom flight
    await page.getByRole("button", { name: "Bookings" }).click();
    await page.getByRole("button", { name: /add booking or activity/i }).click();
    await page.fill('input[placeholder*="IndiGo"]', "IndiGo 6E-412");
    await page.getByRole("button", { name: /save booking/i }).click();
    await page.waitForSelector("text=IndiGo 6E-412", { timeout: 15000 });
    await page.screenshot({ path: path.join(OUT_DIR, "06_goa_bookings_crud_1366.png") });

    // Discover activities inline in workspace
    await page.getByRole("button", { name: /discover activities/i }).click();
    await page.waitForSelector("text=Discovered activities for Goa", { timeout: 15000 });
    await page.screenshot({ path: path.join(OUT_DIR, "07_workspace_discover_panel_1366.png") });

    // Backup options drawer
    await page.getByRole("button", { name: /backup options/i }).click();
    await page.waitForSelector("text=Suggestions only:", { timeout: 15000 });
    await page.screenshot({ path: path.join(OUT_DIR, "08_backup_alternatives_drawer_1366.png") });
    await page.getByRole("button", { name: /close backup alternatives/i }).click();

    // Canonical Kerala demo still intact
    await page.goto(`${FRONTEND_URL}/trips/${keralaId}`, { waitUntil: "domcontentloaded" });
    await waitNoSkeletons(page);
    await page.screenshot({ path: path.join(OUT_DIR, "09_kerala_demo_preserved_1366.png") });

    // My Trips on landing page: Goa shows neutral card, Kerala shows Kerala photo
    await page.goto(`${FRONTEND_URL}/#my-trips`, { waitUntil: "domcontentloaded" });
    await waitNoSkeletons(page);
    await page.waitForSelector("text=Kerala 5-Day Group Escape", { timeout: 15000 });
    await page.screenshot({ path: path.join(OUT_DIR, "10_landing_my_trips_multi_dest_1366.png") });

    // Mobile 390x844 check on Goa workspace
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`${FRONTEND_URL}/trips/${keralaId}`, { waitUntil: "domcontentloaded" });
    await waitNoSkeletons(page);
    await page.screenshot({ path: path.join(OUT_DIR, "11_mobile_workspace_390.png") });

    if (errors.length > 0) {
      throw new Error(`Console/Page errors encountered:\n${errors.join("\n")}`);
    }
    console.log("Phase 5.2 isolated Playwright E2E QA completed cleanly with 0 errors.");
  } finally {
    await browser.close();
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
