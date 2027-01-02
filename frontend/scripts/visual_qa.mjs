import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const OUT_DIR = path.resolve(process.cwd(), "..", "docs", "screenshots", "phase_4_2");
fs.mkdirSync(OUT_DIR, { recursive: true });

const BASE_URL = "http://127.0.0.1:3000";

async function run() {
  const browser = await chromium.launch({ headless: true });
  const errors = [];

  const context = await browser.newContext({ viewport: { width: 1366, height: 768 } });
  const page = await context.newPage();
  page.on("pageerror", (err) => errors.push(`PAGEERROR: ${err.message}`));
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(`CONSOLE_ERROR: ${msg.text()}`);
  });

  // 1. Landing page across viewports
  await page.goto(BASE_URL, { waitUntil: "networkidle" });
  const viewports = [
    [360, 800],
    [390, 844],
    [768, 1024],
    [1366, 768],
    [1920, 1080],
  ];
  for (const [w, h] of viewports) {
    await page.setViewportSize({ width: w, height: h });
    await page.waitForTimeout(250);
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth,
    );
    console.log(`VIEWPORT ${w}x${h} overflow=${overflow}`);
    if (w === 390) {
      await page.screenshot({ path: path.join(OUT_DIR, "landing_mobile_390.png"), fullPage: false });
    }
    if (w === 1366) {
      await page.screenshot({ path: path.join(OUT_DIR, "landing_desktop_1366.png"), fullPage: false });
      await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
      await page.waitForTimeout(300);
      await page.screenshot({ path: path.join(OUT_DIR, "landing_footer_cta_1366.png"), fullPage: false });
      await page.evaluate(() => window.scrollTo(0, 0));
    }
  }

  // 2. Wizard page
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.goto(`${BASE_URL}/new`, { waitUntil: "networkidle" });
  await page.screenshot({ path: path.join(OUT_DIR, "wizard_step1_1366.png"), fullPage: false });

  // 3. Explore Kerala Demo -> Workspace
  await page.goto(BASE_URL, { waitUntil: "networkidle" });
  await page.getByRole("button", { name: /explore kerala demo/i }).first().click();
  await page.waitForURL(/\/trips\/.+/, { timeout: 15000 });
  await page.waitForTimeout(2000);
  await page.screenshot({ path: path.join(OUT_DIR, "workspace_kerala_desktop_1366.png"), fullPage: false });

  // 4. Budget tab
  await page.getByRole("button", { name: /^budget$/i }).click();
  await page.waitForTimeout(800);
  await page.screenshot({ path: path.join(OUT_DIR, "workspace_budget_1366.png"), fullPage: false });

  // 5. AI Assistant drawer + live query
  await page.getByRole("button", { name: /overview/i }).click();
  await page.getByRole("button", { name: /ai assistant/i }).first().click();
  await page.waitForTimeout(400);
  await page.getByRole("button", { name: /how much can we still spend\?/i }).click();
  await page.waitForSelector("text=How I checked this", { timeout: 25000 }).catch(() => {});
  await page.waitForTimeout(500);
  await page.screenshot({ path: path.join(OUT_DIR, "workspace_ai_assistant_1366.png"), fullPage: false });

  // 6. Mobile workspace
  await page.getByRole("button", { name: /close assistant/i }).first().click();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(400);
  const mobileWorkspaceOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  console.log(`WORKSPACE_MOBILE_390 overflow=${mobileWorkspaceOverflow}`);
  await page.screenshot({ path: path.join(OUT_DIR, "workspace_mobile_390.png"), fullPage: false });

  console.log(`ERRORS_COUNT=${errors.length}`);
  if (errors.length > 0) console.log(errors.join("\n"));

  await browser.close();
}

run().catch((e) => {
  console.error(e);
  process.exit(1);
});

