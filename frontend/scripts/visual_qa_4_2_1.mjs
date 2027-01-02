import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const FRONTEND_URL = "http://127.0.0.1:3000";
const OUT_DIR = path.resolve(process.cwd(), "..", "docs", "screenshots", "phase_4_2_1");
fs.mkdirSync(OUT_DIR, { recursive: true });

async function waitForWorkspaceReady(page) {
  await page.waitForSelector("h1:has-text('Kerala 5-Day Group Escape')", { timeout: 20000 });
  await page.waitForSelector("text=₹37,500", { timeout: 15000 });
  await page.waitForSelector("text=Fort Kochi", { timeout: 15000 });
  // Ensure loading skeletons are dismissed
  await page.waitForFunction(
    () => document.querySelectorAll(".animate-pulse").length === 0,
    { timeout: 15000 },
  );
  // Wait for Leaflet map container or explicit fallback
  await page.waitForSelector(".leaflet-container", { timeout: 15000 });
  await page.waitForTimeout(800);
}

async function sendChatAndWait(page, queryText, capturedChats) {
  const prevCount = capturedChats.length;
  const input = page.getByLabel("Message travel assistant");
  await input.fill(queryText);
  await page.getByRole("button", { name: "Send message" }).click();

  const deadline = Date.now() + 45000;
  while (capturedChats.length === prevCount && Date.now() < deadline) {
    await page.waitForTimeout(250);
  }
  if (capturedChats.length === prevCount) {
    throw new Error(`Timed out waiting for /agent/chat response for: ${queryText}`);
  }
  // Wait for pending indicator to disappear and DOM to render
  await page.waitForFunction(
    () => !document.body.innerText.includes("Checking your trip constraints and preparing an answer..."),
    { timeout: 10000 },
  );
  await page.waitForTimeout(400);
  return capturedChats[capturedChats.length - 1];
}

async function run() {
  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ viewport: { width: 1366, height: 768 } });
  const page = await context.newPage();

  const errors = [];
  const capturedChats = [];
  page.on("pageerror", (err) => errors.push(`PAGEERROR: ${err.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") {
      errors.push(`CONSOLE_ERROR: ${msg.text()}`);
    }
  });
  page.on("response", async (res) => {
    if (res.url().endsWith("/chat") && res.request().method() === "POST") {
      try {
        const json = await res.json();
        capturedChats.push({ status: res.status(), body: json });
      } catch {
        capturedChats.push({ status: res.status(), body: null });
      }
    }
  });

  // Load landing page & navigate to Kerala demo
  await page.goto(FRONTEND_URL, { waitUntil: "domcontentloaded", timeout: 25000 });
  await page.waitForSelector("text=Kerala 5-Day Group Escape", { timeout: 20000 });
  await page.getByRole("link", { name: /Kerala 5-Day Group Escape/i }).first().click();

  await waitForWorkspaceReady(page);

  // 1. Desktop trip overview
  await page.screenshot({ path: path.join(OUT_DIR, "01_desktop_trip_overview_1366.png"), fullPage: false });

  // 2. Full itinerary timeline
  await page.getByRole("button", { name: "Itinerary & Map" }).click();
  await page.waitForSelector("text=Day 1 —", { timeout: 10000 });
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(OUT_DIR, "02_full_itinerary_timeline_1366.png"), fullPage: false });

  // 3. Day-specific itinerary (Day 2)
  await page.getByRole("tab", { name: /Day 2/i }).click();
  await page.waitForSelector("text=Day 2 —", { timeout: 10000 });
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(OUT_DIR, "03_day_specific_itinerary_1366.png"), fullPage: false });

  // 4. Interactive map with visible markers (All days)
  await page.getByRole("tab", { name: /All days/i }).click();
  await page.waitForSelector(".leaflet-marker-icon", { timeout: 10000 });
  await page.waitForTimeout(700);
  await page.screenshot({ path: path.join(OUT_DIR, "04_interactive_map_markers_1366.png"), fullPage: false });

  // 5. Budget dashboard including charts
  await page.getByRole("button", { name: "Budget" }).click();
  await page.waitForSelector(".recharts-surface", { timeout: 15000 });
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(OUT_DIR, "05_budget_dashboard_charts_1366.png"), fullPage: false });

  // 6. Bookings panel
  await page.getByRole("button", { name: "Bookings" }).click();
  await page.waitForSelector("text=Transportation", { timeout: 10000 });
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(OUT_DIR, "06_bookings_panel_1366.png"), fullPage: false });

  // Return to Overview & open AI Assistant
  await page.getByRole("button", { name: "Overview" }).click();
  await page.waitForSelector("text=Trip readiness", { timeout: 10000 });
  await page.getByRole("button", { name: /ai assistant/i }).first().click();
  await page.waitForSelector("text=Your personal travel companion", { timeout: 10000 });

  // Start fresh conversation
  await page.getByRole("button", { name: "Start new conversation" }).click();
  await page.waitForTimeout(200);

  // Q1: How much can we still spend?
  const q1 = await sendChatAndWait(page, "How much can we still spend?", capturedChats);
  console.log("Q1_RESULT:", JSON.stringify({
    status: q1.status,
    provider: q1.body?.provider_used,
    model: q1.body?.model_used,
    ai_status: q1.body?.ai_status,
    tools: q1.body?.tools_executed,
    latency: q1.body?.latency_breakdown,
    total_ms: q1.body?.total_latency_ms,
    active_modified: q1.body?.active_state_modified,
    answer_preview: q1.body?.answer?.slice(0, 180),
  }));
  await page.screenshot({ path: path.join(OUT_DIR, "07_ai_budget_conversation_1366.png"), fullPage: false });

  // Q2: What activities are scheduled on Day 2?
  const q2 = await sendChatAndWait(page, "What activities are scheduled on Day 2?", capturedChats);
  console.log("Q2_RESULT:", JSON.stringify({
    status: q2.status,
    provider: q2.body?.provider_used,
    model: q2.body?.model_used,
    ai_status: q2.body?.ai_status,
    tools: q2.body?.tools_executed,
    latency: q2.body?.latency_breakdown,
    total_ms: q2.body?.total_latency_ms,
    active_modified: q2.body?.active_state_modified,
    answer_preview: q2.body?.answer?.slice(0, 180),
  }));
  await page.screenshot({ path: path.join(OUT_DIR, "08_ai_itinerary_conversation_1366.png"), fullPage: false });

  // Q3: What happens if the second activity gets cancelled?
  const q3 = await sendChatAndWait(page, "What happens if the second activity gets cancelled?", capturedChats);
  console.log("Q3_RESULT:", JSON.stringify({
    status: q3.status,
    provider: q3.body?.provider_used,
    model: q3.body?.model_used,
    ai_status: q3.body?.ai_status,
    tools: q3.body?.tools_executed,
    latency: q3.body?.latency_breakdown,
    total_ms: q3.body?.total_latency_ms,
    active_modified: q3.body?.active_state_modified,
    answer_preview: q3.body?.answer?.slice(0, 180),
  }));

  // Q4: Our train is delayed by six hours. Fix the itinerary without changing confirmed bookings.
  const q4 = await sendChatAndWait(
    page,
    "Our train is delayed by six hours. Fix the itinerary without changing confirmed bookings.",
    capturedChats,
  );
  if (q4.body?.proposal_id) {
    await page.waitForSelector("text=Proposed itinerary update", { timeout: 10000 }).catch(() => {});
  }
  console.log("Q4_RESULT:", JSON.stringify({
    status: q4.status,
    provider: q4.body?.provider_used,
    model: q4.body?.model_used,
    ai_status: q4.body?.ai_status,
    tools: q4.body?.tools_executed,
    proposal_id: q4.body?.proposal_id,
    latency: q4.body?.latency_breakdown,
    total_ms: q4.body?.total_latency_ms,
    active_modified: q4.body?.active_state_modified,
    answer_preview: q4.body?.answer?.slice(0, 180),
  }));
  await page.screenshot({ path: path.join(OUT_DIR, "09_ai_recovery_proposal_1366.png"), fullPage: false });

  // Q5: Can we reduce our total budget to INR 32,500?
  const q5 = await sendChatAndWait(page, "Can we reduce our total budget to INR 32,500?", capturedChats);
  console.log("Q5_RESULT:", JSON.stringify({
    status: q5.status,
    provider: q5.body?.provider_used,
    model: q5.body?.model_used,
    ai_status: q5.body?.ai_status,
    tools: q5.body?.tools_executed,
    latency: q5.body?.latency_breakdown,
    total_ms: q5.body?.total_latency_ms,
    active_modified: q5.body?.active_state_modified,
    answer_preview: q5.body?.answer?.slice(0, 180),
  }));

  // 10. Mobile trip overview (390x844)
  await page.getByRole("button", { name: /close assistant/i }).first().click();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(400);
  const mobileOverviewOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  console.log(`MOBILE_OVERVIEW_390 overflow=${mobileOverviewOverflow}`);
  await page.screenshot({ path: path.join(OUT_DIR, "10_mobile_trip_overview_390.png"), fullPage: false });

  // 11. Mobile itinerary
  await page.getByRole("button", { name: "Itinerary & Map" }).click();
  await page.waitForSelector("text=Day 1 —", { timeout: 10000 });
  await page.waitForTimeout(400);
  const mobileItinOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  console.log(`MOBILE_ITINERARY_390 overflow=${mobileItinOverflow}`);
  await page.screenshot({ path: path.join(OUT_DIR, "11_mobile_itinerary_390.png"), fullPage: false });

  // 12. Mobile AI conversation
  await page.getByRole("button", { name: /ai assistant/i }).first().click();
  await page.waitForSelector("text=Travel Assistant", { timeout: 10000 });
  await page.waitForTimeout(400);
  const mobileAiOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  console.log(`MOBILE_AI_390 overflow=${mobileAiOverflow}`);
  await page.screenshot({ path: path.join(OUT_DIR, "12_mobile_ai_conversation_390.png"), fullPage: false });

  console.log(`ERRORS_COUNT=${errors.length}`);
  if (errors.length > 0) console.log(errors.join("\n"));

  await browser.close();
  if (errors.length > 0 || mobileOverviewOverflow || mobileItinOverflow || mobileAiOverflow) {
    process.exit(1);
  }
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});
