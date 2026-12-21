import { expect, test } from "@playwright/test";

test("landing presents interactive evidence-backed previews", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "From business questions to verified answers." })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Monthly revenue trends" })).toBeVisible();
  await expect(page.locator(".preview-kpis strong").first()).toBeVisible();
  await page.getByRole("button", { name: "Regional drivers" }).click();
  await expect(page.getByRole("heading", { name: "Regional revenue drivers" })).toBeVisible();
  await page.getByRole("link", { name: "Launch demo" }).first().click();
  await expect(page.getByRole("textbox", { name: "Business question" })).toBeVisible();
});

test("workspace streams investigations and links charts, SQL and evidence", async ({ page }) => {
  test.skip(process.env.QP_E2E_REPLAY === "true", "Recorded deployment has no live event service.");
  await page.goto("/workspace");
  await page.getByLabel("Analysis mode").selectOption("deep");
  const question = page.getByRole("textbox", { name: "Business question" });
  await question.fill("Why did revenue decrease in the South region?");
  const streaming = page.waitForResponse((response) => response.url().endsWith("/events") && response.ok());
  await page.getByRole("button", { name: "Run analysis" }).click();
  await streaming;
  await expect(page.getByRole("heading", { name: "Regional revenue drivers", exact: true }).first()).toBeVisible();
  await expect(page.getByText("Investigating drivers")).toBeVisible();
  await expect(page.getByText("SQL policy", { exact: true })).toBeVisible();
  await expect(page.getByRole("img", { name: "Contribution by category" })).toBeVisible();
  await expect(page.getByText(/South net revenue changed/)).toBeVisible();
  await page.getByRole("button", { name: "SQL", exact: true }).click();
  await expect(page.getByText("Validated read-only SQL")).toBeVisible();
  await page.getByRole("button", { name: "View supporting evidence" }).click();
  await expect(page.getByText("Applied bindings")).toBeVisible();
});

test("resumes after reload, follows context, pins a result, and exports PDF", async ({ page }) => {
  test.skip(process.env.QP_E2E_REPLAY === "true", "Recorded deployment has no checkpoint service.");
  await page.goto("/workspace");
  const question = page.getByRole("textbox", { name: "Business question" });
  await question.fill("Show revenue.");
  await page.getByRole("button", { name: "Run analysis" }).click();
  await expect(page.getByText("A detail is needed", { exact: true })).toBeVisible();
  await page.reload();
  await page.getByRole("link", { name: "Show revenue", exact: true }).click();
  await expect(page.getByText("A detail is needed", { exact: true })).toBeVisible();
  await question.fill("By month for the past 12 months.");
  await page.getByRole("button", { name: "Run analysis" }).click();
  await expect(page.getByText(/highest month in the selected period/)).toBeVisible();
  await page.route("**/api/analysis/*/events", (route) => route.abort());
  await page.getByRole("button", { name: "Break this down by region." }).click();
  await expect(page.getByRole("heading", { name: "Revenue by region", exact: true }).first()).toBeVisible();
  await page.unroute("**/api/analysis/*/events");
  await page.getByRole("button", { name: "Pin result" }).click();
  await expect(page.getByText("Saved to your dashboard.")).toBeVisible();
  await page.getByRole("button", { name: "Export" }).click();
  const pendingDownload = page.waitForEvent("download");
  await page.getByRole("button", { name: "PDF report" }).click();
  const downloaded = await pendingDownload;
  expect(downloaded.suggestedFilename()).toMatch(/\.pdf$/);
  await page.getByRole("link", { name: "Saved dashboards" }).click();
  await expect(page.getByRole("heading", { name: "Saved dashboards", level: 1 })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Revenue by region", level: 2 })).toBeVisible();
  await page.getByRole("combobox", { name: /Region/ }).selectOption("South");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page.getByRole("cell", { name: "South", exact: true })).toBeVisible();
  await expect(page.getByRole("cell", { name: "North", exact: true })).toHaveCount(0);
});

test("playground validates and executes reads and rejects mutations", async ({ page }) => {
  test.skip(process.env.QP_E2E_REPLAY === "true" || process.env.QP_E2E_PUBLIC === "true",
    "Public deployments restrict direct SQL.");
  await page.goto("/sql");
  await expect(page.locator(".cm-content")).toBeVisible();
  await page.getByRole("button", { name: "Explain SQL" }).click();
  await expect(page.getByRole("heading", { name: "SQL explanation" })).toBeVisible();
  await page.getByRole("button", { name: "Execute validated query" }).click();
  await expect(page.getByRole("heading", { name: "Query results" })).toBeVisible();
  await expect(page.getByRole("cell", { name: "South", exact: true })).toBeVisible();
  await page.locator(".cm-content").fill("DELETE FROM orders");
  await page.getByRole("button", { name: "Validate query" }).click();
  await expect(page.getByText("Only one read-only SELECT statement is permitted.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Execute validated query" })).toBeDisabled();
});

test("mobile navigation, schema selection, and measured evaluations work", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/workspace");
  await expect(page.getByRole("textbox", { name: "Business question" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(391);
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Database explorer" }).click();
  await page.getByRole("button", { name: /^customers / }).click();
  await expect(page.getByRole("heading", { name: "customers", exact: true })).toBeVisible();
  await expect(page.getByText("synthetic_email", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Evaluations", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Evaluation dashboard" })).toBeVisible();
  await expect(page.getByText("Result equivalence", { exact: true })).toBeVisible();
});

test("hosted replay opens predefined questions without a model", async ({ page }) => {
  test.skip(process.env.QP_E2E_REPLAY !== "true", "Run this only against the replay deployment.");
  await page.goto("/workspace");
  await expect(page.getByText("Demo replay", { exact: true })).toBeVisible();
  await page.getByRole("textbox", { name: "Business question" }).fill("Which product categories declined last quarter?");
  await page.getByRole("button", { name: "Run analysis" }).click();
  await expect(page.getByRole("heading", { name: "Category performance", exact: true }).first()).toBeVisible();
  await expect(page.getByText("View supporting evidence")).toBeVisible();
});
