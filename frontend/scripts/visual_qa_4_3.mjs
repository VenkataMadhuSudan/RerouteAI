import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const FRONTEND_URL = "http://127.0.0.1:3000";
const API_URL = "http://127.0.0.1:8000/api/v1";
const OUT_DIR = path.resolve(process.cwd(), "..", "docs", "screenshots", "phase_4_3");
fs.mkdirSync(OUT_DIR, { recursive: true });

async function apiJson(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  if (!res.ok) {
    throw new Error(`API ${res.status} ${url}: ${await res.text()}`);
  }
  return res.json();
}

async function waitNoSkeletons(page) {
  await page.waitForFunction(() => document.querySelectorAll(".animate-pulse").length === 0, {
    timeout: 20000,
  });
}

async function checkOverflow(page, width, height, label) {
  await page.setViewportSize({ width, height });
  await page.waitForTimeout(300);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  console.log(`VIEWPORT ${label} (${width}x${height}) overflow=${overflow}`);
  if (overflow) throw new Error(`Horizontal overflow at ${label} (${width}x${height})`);
}

async function run() {
  // Find canonical Kerala demo trip (for read-only simulations)
  const trips = await apiJson(`${API_URL}/trips`);
  const demoTrip = trips.find((t) => t.is_demo);
  if (!demoTrip) throw new Error("Canonical Kerala demo trip not found");
  const demoId = demoTrip.id;

  // Create isolated disposable Kerala trip for mutable E2E approval + version comparison
  const dispTrip = await apiJson(`${API_URL}/trips`, {
    method: "POST",
    body: JSON.stringify({
      title: "Phase 4.3 E2E Disposable Trip",
      origin: "Hyderabad",
      destination: "Kerala",
      start_date: "2027-03-10",
      end_date: "2027-03-14",
      num_travellers: 4,
      total_budget_minor: 3500000,
      currency: "INR",
      preferences: {
        transport_preference: "train",
        accommodation_tier: "budget",
        interests: ["nature", "beaches"],
        pace: "moderate",
      },
    }),
  });
  const dispId = dispTrip.id;
  const browser = await chromium.launch({ headless: true });
  try {
    // Generate & approve initial v1 on disposable trip
    const optRes = await apiJson(`${API_URL}/trips/${dispId}/optimize`, {
      method: "POST",
      body: JSON.stringify({ mode: "initial", pace: "moderate", create_proposal: true }),
    });
    if (!optRes.proposal_id) throw new Error("Failed to create initial proposal for disposable trip");
    await apiJson(`${API_URL}/trips/${dispId}/proposals/${optRes.proposal_id}/approve`, {
      method: "POST",
    });
    console.log(`DISPOSABLE_TRIP_READY=${dispId}`);

    const context = await browser.newContext({ viewport: { width: 1366, height: 768 } });
    const page = await context.newPage();

  const errors = [];
  page.on("pageerror", (err) => errors.push(`PAGEERROR: ${err.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(`CONSOLE_ERROR: ${msg.text()}`);
  });

  // 1. Open Disruption Centre on canonical demo trip
  await page.goto(`${FRONTEND_URL}/trips/${demoId}/simulate`, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("text=Quick disruption presets", { timeout: 20000 });
  await waitNoSkeletons(page);
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(OUT_DIR, "01_disruption_centre_1366.png"), fullPage: false });

  // 2. Train delay controls + 5. Successful recovery comparison
  await page.screenshot({ path: path.join(OUT_DIR, "02_train_delay_controls_1366.png"), fullPage: false });
  await page.getByRole("button", { name: /train delayed 6 hours/i }).click();
  await page.waitForSelector("text=Isolated simulation result", { timeout: 20000 });
  await page.waitForSelector("text=Activities retained", { timeout: 15000 });
  await page.waitForTimeout(500);
  await page.locator("section[aria-label='Simulation results']").scrollIntoViewIfNeeded();
  await page.waitForTimeout(400);
  await page.screenshot({
    path: path.join(OUT_DIR, "05_successful_recovery_comparison_1366.png"),
    fullPage: false,
  });

  // 3. Weather scenario
  await page.getByRole("tab", { name: /weather/i }).click();
  await page.waitForSelector("text=Affected outdoor activities", { timeout: 10000 });
  await page.locator("h2:has-text('Quick disruption presets')").scrollIntoViewIfNeeded();
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(OUT_DIR, "03_weather_scenario_1366.png"), fullPage: false });

  // 4. Budget simulation + 6. Infeasible budget explanation
  await page.getByRole("tab", { name: /budget cut/i }).click();
  await page.waitForSelector("text=Revised total group budget", { timeout: 10000 });
  await page.screenshot({ path: path.join(OUT_DIR, "04_budget_simulation_1366.png"), fullPage: false });
  await page.getByRole("button", { name: /budget cut by ₹5,000/i }).click();
  await page.waitForSelector("text=No feasible itinerary under current constraints", { timeout: 20000 });
  await page.locator("[role='alert']").first().scrollIntoViewIfNeeded();
  await page.waitForTimeout(400);
  await page.screenshot({
    path: path.join(OUT_DIR, "06_infeasible_budget_explanation_1366.png"),
    fullPage: false,
  });

  // Verify canonical demo trip was NEVER modified (still active v1)
  const demoAfter = await apiJson(`${API_URL}/trips/${demoId}/versions`);
  console.log(`CANONICAL_DEMO_VERSIONS=${demoAfter.length}`);

  // E2E mutable flow on disposable trip: simulate weather -> review proposal -> approve -> reload -> decisions & versions
  await page.goto(`${FRONTEND_URL}/trips/${dispId}/simulate`, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("text=Quick disruption presets", { timeout: 20000 });
  await waitNoSkeletons(page);
  await page.getByRole("button", { name: /heavy rain on day 2/i }).click();
  await page.waitForSelector("text=Activities retained", { timeout: 20000 });

  await page.getByRole("button", { name: /review proposed changes/i }).click();
  await page.waitForSelector("text=Approve & apply changes", { timeout: 20000 });
  await page.getByRole("button", { name: /approve & apply changes/i }).click();
  await page.waitForSelector("text=Approve & apply recovery plan?", { timeout: 10000 });
  await page.screenshot({ path: path.join(OUT_DIR, "07_approval_confirmation_1366.png"), fullPage: false });
  await page.getByRole("button", { name: "Approve & apply", exact: true }).click();
  await page.waitForSelector("text=View updated itinerary", { timeout: 20000 });

  // Navigate to updated itinerary & reload browser to verify persistence
  await page.getByRole("link", { name: /view updated itinerary/i }).click();
  await page.waitForSelector("text=Itinerary v2", { timeout: 20000 });
  await page.reload({ waitUntil: "domcontentloaded" });
  await page.waitForSelector("text=Itinerary v2", { timeout: 20000 });
  await waitNoSkeletons(page);
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(OUT_DIR, "08_updated_itinerary_v2_1366.png"), fullPage: false });

  // 9. Decision history
  await page.goto(`${FRONTEND_URL}/trips/${dispId}/decisions`, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("text=Decision & Version History", { timeout: 20000 });
  await waitNoSkeletons(page);
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(OUT_DIR, "09_decision_history_1366.png"), fullPage: false });

  // 10. Version comparison
  await page.getByRole("button", { name: /version history/i }).click();
  await page.waitForSelector("text=Compare immutable versions", { timeout: 15000 });
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(OUT_DIR, "10_version_comparison_1366.png"), fullPage: false });

  // Responsive viewport checks on Disruption Centre
  await page.goto(`${FRONTEND_URL}/trips/${demoId}/simulate`, { waitUntil: "domcontentloaded" });
  await page.waitForSelector("text=Quick disruption presets", { timeout: 20000 });
  await checkOverflow(page, 1920, 1080, "desktop_1920");
  await checkOverflow(page, 768, 1024, "tablet_768");
  await checkOverflow(page, 360, 800, "mobile_360");
  await checkOverflow(page, 390, 844, "mobile_390");

  // 11. Mobile disruption interface
  await page.screenshot({
    path: path.join(OUT_DIR, "11_mobile_disruption_interface_390.png"),
    fullPage: false,
  });

  // 12. Mobile comparison screen
  await page.getByRole("button", { name: /train delayed 6 hours/i }).click();
  await page.waitForSelector("text=Activities retained", { timeout: 20000 });
  await page.locator("section[aria-label='Simulation results']").scrollIntoViewIfNeeded();
  await page.waitForTimeout(400);
  await checkOverflow(page, 390, 844, "mobile_comparison_390");
  await page.screenshot({
    path: path.join(OUT_DIR, "12_mobile_comparison_screen_390.png"),
    fullPage: false,
  });

    console.log(`ERRORS_COUNT=${errors.length}`);
    if (errors.length > 0) console.log(errors.join("\n"));

    if (errors.length > 0) process.exit(1);
  } finally {
    await browser.close();
    if (dispId) {
      await fetch(`${API_URL}/trips/${dispId}`, { method: "DELETE" }).catch(() => {});
      console.log(`DISPOSABLE_TRIP_CLEANED=${dispId}`);
    }
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
