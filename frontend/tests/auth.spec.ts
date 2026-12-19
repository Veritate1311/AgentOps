import { test, expect } from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";

test("sign-in matches approved palette, providers and responsive layout", async ({ page }, testInfo) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/signin");
  await expect(page.getByRole("heading", { name: "Sign in to AgentOps" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue with Microsoft" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue with Google" })).toBeVisible();
  await expect(page.getByText("Wireframe mode")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Sign out" })).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--background").trim().toUpperCase())).toBe("#EDEEF5");
  await fs.mkdir(path.resolve("../docs/evidence/authentication"), { recursive: true });
  await page.screenshot({ path: path.resolve(`../docs/evidence/authentication/signin-${testInfo.project.name}.png`), fullPage: true });
  expect(errors).toEqual([]);
});

test("protected pages require backend authentication", async ({ page, request }) => {
  await page.goto("/onboarding");
  await expect(page).toHaveURL(/\/signin\?error=expired/);
  await page.goto("/workspaces");
  await expect(page).toHaveURL(/\/signin\?error=expired/);
  const response = await request.get("/api/me/workspaces");
  expect(response.status()).toBe(401);
});

test("unconfigured provider fails safely through same-origin API", async ({ page }) => {
  await page.goto("/signin");
  await page.getByRole("button", { name: "Continue with Microsoft" }).click();
  await expect(page).toHaveURL(/\/signin\?error=unavailable/);
  await expect(page.locator("main [role=alert]")).toContainText("Sign-in is temporarily unavailable");
});

test("failure, expiry, access denial and help are usable", async ({ page }, testInfo) => {
  await page.goto("/signin?error=failed");
  await expect(page.locator("main [role=alert]")).toContainText("couldn’t complete sign-in");
  await page.screenshot({ path: path.resolve(`../docs/evidence/authentication/failure-${testInfo.project.name}.png`), fullPage: true });
  await page.goto("/signin?error=expired");
  await expect(page.locator("main [role=alert]")).toContainText("session has expired");
  await page.getByRole("link", { name: "Contact your administrator" }).click();
  await expect(page.getByRole("heading", { name: "Access requires approval" })).toBeVisible();
  await page.getByText("Privacy", { exact: true }).click();
  await expect(page.getByText("Account details and authentication events", { exact: false })).toBeVisible();
});

test("real browser callback, profile, membership gate, logout and expiry", async ({ page, request }, testInfo) => {
  test.skip(process.env.AGENTOPS_E2E !== "1", "Requires the isolated test-only OIDC server; never bypasses production authentication");
  const testBackend = "http://localhost:8000";
  await request.post(`${testBackend}/test-provider/reset`);
  await page.goto("/signin");
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await expect(page).toHaveURL(/\/onboarding$/);
  await expect(page.getByRole("heading", { name: "Complete your profile" })).toBeVisible();
  await page.screenshot({ path: path.resolve(`../docs/evidence/authentication/onboarding-${testInfo.project.name}.png`), fullPage: true });
  await page.getByLabel("Full name").fill("Browser Test User");
  await page.getByRole("button", { name: "Continue to workspaces" }).click();
  await expect(page.getByRole("heading", { name: "Create your first workspace" })).toBeVisible();
  expect((await request.get("/api/workspaces/unknown/access")).status()).toBe(401);
  await request.post(`${testBackend}/test-provider/membership`);
  await page.reload();
  await expect(page.getByRole("link", { name: "Open workspace" })).toBeVisible();
  await page.getByRole("link", { name: "Open workspace" }).click();
  await expect(page.locator("main [role=status]")).toContainText("Access verified");
  await page.screenshot({ path: path.resolve(`../docs/evidence/authentication/workspaces-${testInfo.project.name}.png`), fullPage: true });
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/signedout/);
  await page.goto("/workspaces");
  await expect(page).toHaveURL(/\/signin\?error=expired/);
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await expect(page).toHaveURL(/\/workspaces$/);
  // URL changes before the workspace access requests finish. Wait for their rendered result.
  await expect(page.getByRole("link", { name: "Open workspace", exact: true })).toBeVisible();
  expect((await request.post(`${testBackend}/test-provider/expire`)).ok()).toBe(true);
  // Use the same session cookie in a fresh page: an existing page may also redirect on a 401.
  // This checks the protected route without racing that redirect against an explicit reload.
  const expiredPage = await page.context().newPage();
  try {
    await expiredPage.goto("/workspaces");
    await expect(expiredPage).toHaveURL(/\/signin\?error=expired/);
    await expect(expiredPage.locator("main [role=alert]")).toContainText("session has expired");
    expect((await expiredPage.request.get("/api/me/workspaces")).status()).toBe(401);
  } finally { await expiredPage.close(); }
});
