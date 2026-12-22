import { test, expect } from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";
import { productModules } from "../components/product-modules";

test.beforeEach(() => test.skip(process.env.AGENTOPS_E2E !== "1", "Requires isolated full-stack test harness"));

test("module navigation distinguishes planned functionality and keeps account access usable", async ({ page, request }, info) => {
  await request.post("http://localhost:8000/test-provider/reset");
  await page.goto("/signin");
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await expect(page).toHaveURL(/\/onboarding$/);
  await page.getByRole("button", { name: "Continue to workspaces" }).click();
  await page.getByRole("link", { name: "Create workspace", exact: true }).click();
  await page.getByLabel("Workspace name", { exact: true }).fill("Platform review");
  await page.getByRole("button", { name: "Create workspace", exact: true }).click();
  await page.getByRole("link", { name: "Open workspace", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Platform review", exact: true })).toBeVisible();
  const base = new URL(page.url()).pathname;
  for (const module of productModules.filter(module => !["models","playground","runs","tools","knowledge","governance"].includes(module.slug))) {
    const toggle = page.getByRole("button", { name: "Toggle navigation", exact: true });
    if (await toggle.isVisible() && await toggle.getAttribute("aria-expanded") !== "true") await toggle.click();
    const link = page.getByRole("navigation", { name: "Workspace navigation", exact: true }).getByRole("link", { name: `${module.label} ${module.status}`, exact: true });
    await link.click();
    await expect(page).toHaveURL(`${base}/${module.slug}`);
    await expect(link).toHaveAttribute("aria-current", "page");
    const close = page.getByRole("button", { name: "Close navigation", exact: true });
    if (await close.isVisible()) await close.click();
    await expect(page.getByRole("heading", { name: module.label, exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Next development step", exact: true })).toBeVisible();
    await expect(page.locator("main .notice")).toContainText(module.slug === "deployments" ? "Deployment actions are not implemented yet" : "not implemented yet");
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  }
  await page.goto(`${base}/knowledge`);
  await expect(page.getByRole("heading", { name: "Knowledge", exact: true })).toBeVisible();
  const toggle = page.getByRole("button", { name: "Toggle navigation", exact: true });
  if (await toggle.isVisible()) await toggle.click();
  await page.getByRole("button", { name: "Account menu", exact: true }).click();
  await expect(page.getByRole("navigation", { name: "Account options", exact: true }).getByRole("link", { name: "Members & roles", exact: true })).toBeVisible();
  await fs.mkdir(path.resolve("../docs/evidence/modules"), { recursive: true });
  await page.screenshot({ path: path.resolve(`../docs/evidence/modules/navigation-${info.project.name}.png`), fullPage: true });
});
