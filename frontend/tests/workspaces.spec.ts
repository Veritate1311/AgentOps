import { test, expect, Page, APIRequestContext } from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";

async function setup(page: Page, request: APIRequestContext) {
  await request.post("http://localhost:8000/test-provider/reset");
  await page.goto("/signin");
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await expect(page).toHaveURL(/\/onboarding$/);
  await page.getByRole("button", { name: "Continue to workspaces" }).click();
  await expect(page.getByRole("heading", { name: "No workspace access yet" })).toBeVisible();
}

async function screenshot(page: Page, name: string, project: string) {
  await fs.mkdir(path.resolve("../docs/evidence/workspaces"), { recursive: true });
  await page.evaluate(() => { if (document.activeElement instanceof HTMLElement) document.activeElement.blur(); window.scrollTo(0, 0); });
  await page.screenshot({ path: path.resolve(`../docs/evidence/workspaces/${name}-${project}.png`), fullPage: true });
}

async function menu(page: Page, link: string) {
  if (await page.getByRole("button", { name: "Toggle navigation" }).isVisible())
    await page.getByRole("button", { name: "Toggle navigation" }).click();
  const options = page.getByRole("navigation", { name: "Account options" });
  if (!await options.isVisible()) await page.getByRole("button", { name: /Browser Test User/ }).click();
  await options.getByRole("link", { name: link, exact: true }).click();
  const close = page.getByRole("button", { name: "Close navigation" });
  if (await close.isVisible()) await close.click();
}

test.beforeEach(async () => {
  test.skip(process.env.AGENTOPS_E2E !== "1", "Requires isolated test-only database and OIDC server");
});

test("ordinary accounts cannot self-assign administration or create workspaces", async ({ page, request }) => {
  await setup(page, request);
  await expect(page.getByRole("link", { name: "Create workspace" })).toHaveCount(0);
  await page.goto("/workspaces/new");
  await expect(page).toHaveURL(/\/access-denied$/);
  await page.goto("/workspaces/manage");
  await expect(page).toHaveURL(/\/access-denied$/);
  const response = await page.request.get("/api/admin/users?email=member%40example.test");
  expect(response.status()).toBe(403);
});

test("create workspace, manage members, protect final admin and revoke access", async ({ page, request, browser }, info) => {
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.message));
  await setup(page, request);
  await request.post("http://localhost:8000/test-provider/bootstrap");
  await page.reload();
  await expect(page.getByRole("heading", { name: "Create your first workspace" })).toBeVisible();
  await page.getByRole("link", { name: "Create workspace", exact: true }).click();
  await page.getByLabel("Workspace name", { exact: true }).fill("Bank contract review");
  await page.getByLabel("Description (optional)").fill("Legal project for approved bank contracts and policies.");
  await page.getByRole("button", { name: "Assign myself" }).click();
  await screenshot(page, "create-workspace", info.project.name);
  await page.getByRole("button", { name: "Create workspace", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Workspace created" })).toBeVisible();
  await page.getByRole("link", { name: "Open workspace", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Bank contract review", exact: true })).toBeVisible();
  await expect(page.locator("main [role=status]")).toContainText("Access verified");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await screenshot(page, "workspace-overview", info.project.name);
  await expect(page).toHaveURL(/\/workspaces\/[0-9a-f-]+$/);
  const wid = new URL(page.url()).pathname.split("/").at(-1)!;
  await menu(page, "Members & roles");
  await expect(page.getByRole("heading", { name: "Members & roles" })).toBeVisible();
  await page.getByRole("button", { name: /Edit access for Browser Test User/ }).click();
  await page.getByRole("dialog").getByLabel("Access status").selectOption("revoked");
  await page.getByRole("button", { name: "Confirm access change" }).click();
  await expect(page.getByRole("dialog").getByRole("alert")).toContainText("Assign another active workspace administrator");
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await page.getByLabel("Registered user email").fill("member@example.test");
  await page.getByRole("button", { name: "Find account" }).click();
  await page.getByRole("button", { name: /Maya Chen/ }).click();
  await page.getByRole("combobox", { name: "Role", exact: true }).selectOption("Approver");
  await page.getByRole("button", { name: "Add member", exact: true }).click();
  await expect(page.getByRole("row", { name: /Maya Chen/ })).toContainText("Approver");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await screenshot(page, "members-and-roles", info.project.name);

  // A second real browser context has an actual DB session for the ordinary member.
  const context = await browser.newContext({ baseURL: "http://localhost:3000" });
  try {
    await context.request.post("http://localhost:8000/test-provider/member-session");
    const member = await context.newPage();
    await member.goto(`/workspaces/${wid}`);
    await expect(member.getByRole("heading", { name: "Bank contract review", exact: true })).toBeVisible();
    expect((await context.request.get(`/api/workspaces/${wid}/members`)).status()).toBe(403);
    await member.goto(`/workspaces/${wid}/members`);
    await expect(member).toHaveURL(/\/access-denied$/);

    const row = page.getByRole("row", { name: /Maya Chen/ });
    await row.getByRole("button", { name: /Edit access/ }).click();
    await page.getByRole("dialog").getByLabel("Access status").selectOption("revoked");
    await screenshot(page, "revoke-confirmation", info.project.name);
    await page.getByRole("button", { name: "Confirm access change" }).click();
    await expect(row).toContainText("revoked");
    expect((await context.request.get(`/api/workspaces/${wid}/access`)).status()).toBe(403);
    await member.goto(`/workspaces/${wid}`);
    await expect(member).toHaveURL(/\/access-denied$/);
  } finally { await context.close(); }
  await menu(page, "Workspace settings");
  await page.getByLabel("Workspace name", { exact: true }).fill("Bank contract review · Legal");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.locator("main [role=status]")).toContainText("Workspace settings saved");
  await screenshot(page, "workspace-settings", info.project.name);
  expect(errors).toEqual([]);
});

test("platform administrator assignment does not implicitly grant workspace content access", async ({ page, request }) => {
  await setup(page, request);
  await request.post("http://localhost:8000/test-provider/bootstrap");
  await page.reload();
  await page.getByRole("link", { name: "Create workspace", exact: true }).click();
  await page.getByLabel("Workspace name", { exact: true }).fill("Independent legal team");
  await page.getByLabel("Registered user email").fill("member@example.test");
  await page.getByRole("button", { name: "Find account" }).click();
  await page.getByRole("button", { name: /Maya Chen/ }).click();
  await page.getByRole("button", { name: "Create workspace", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Workspace created" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open workspace", exact: true })).toHaveCount(0);
  await page.getByRole("link", { name: "View workspace settings" }).click();
  await expect(page).toHaveURL(/\/workspaces\/[0-9a-f-]+\/settings$/);
  const wid = new URL(page.url()).pathname.split("/")[2];
  await expect(page.getByRole("heading", { name: "Workspace settings" })).toBeVisible();
  expect((await page.request.get(`/api/workspaces/${wid}/access`)).status()).toBe(403);
  await page.goto(`/workspaces/${wid}`);
  await expect(page).toHaveURL(/\/access-denied$/);
});
