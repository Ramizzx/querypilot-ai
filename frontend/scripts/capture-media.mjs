import { chromium, devices } from "playwright";
import { mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const output = path.join(root, "screenshots");
const baseURL = process.env.QP_E2E_URL ?? "http://127.0.0.1:3000";
await mkdir(output, { recursive: true });

const browser = await chromium.launch({ executablePath: process.env.QP_CHROME_PATH, headless: true });
const desktop = await browser.newContext({ viewport: { width: 1440, height: 950 }, deviceScaleFactor: 1, baseURL });
const page = await desktop.newPage();
page.setDefaultTimeout(35_000);

async function screen(page, name) {
  await page.screenshot({ path: path.join(output, name + ".png"), animations: "disabled", timeout: 40_000 });
  console.log("Captured " + name);
}

try {
  await page.goto("/", { timeout: 60_000 });
  await page.locator(".plot-container").first().waitFor();
  await screen(page, "landing");

  await page.goto("/workspace", { timeout: 60_000 });
  await page.locator(".plot-container").first().waitFor();
  await screen(page, "workspace");

  await page.getByLabel("Analysis mode").selectOption("deep");
  await page.getByRole("textbox", { name: "Business question" }).fill("Why did revenue decrease in the South region?");
  await page.getByRole("button", { name: "Run analysis" }).click();
  await page.getByText(/South net revenue changed/).waitFor();
  await page.locator(".plot-container").first().waitFor();
  await screen(page, "investigation");

  await page.getByRole("button", { name: "SQL", exact: true }).click();
  await page.getByText("Validated read-only SQL").waitFor();
  await screen(page, "lineage");

  await page.goto("/sql");
  await page.getByRole("button", { name: "Explain SQL" }).click();
  await page.getByRole("heading", { name: "SQL explanation" }).waitFor();
  await page.getByRole("button", { name: "Execute validated query" }).click();
  await page.getByRole("heading", { name: "Query results" }).waitFor();
  await screen(page, "sql-playground");

  await page.goto("/schema");
  await page.getByRole("button", { name: /^orders / }).waitFor();
  await screen(page, "schema");

  await page.goto("/evaluations");
  await page.getByText("Result equivalence", { exact: true }).waitFor();
  await screen(page, "evaluations");

  const mobile = await browser.newContext({ ...devices["iPhone 15"], deviceScaleFactor: 1, baseURL });
  const phone = await mobile.newPage();
  await phone.goto("/workspace");
  await phone.getByRole("heading", { name: "Monthly revenue trends", exact: true }).first().waitFor();
  await phone.locator(".plot-container").first().waitFor();
  await screen(phone, "mobile");
  await mobile.close();
} finally {
  await desktop.close();
  await browser.close();
}
