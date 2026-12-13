import { test, expect, Page, APIRequestContext } from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";

async function setup(page: Page, request: APIRequestContext) {
  await request.post("http://localhost:8000/test-provider/reset");
  await page.goto("/signin");
  await page.getByRole("button", { name: "Continue with Google" }).click();
  await expect(page).toHaveURL(/\/onboarding$/);
  await page.getByRole("button", { name: "Continue to workspaces" }).click();
  await expect(page.getByRole("heading", { name: "Create your first workspace" })).toBeVisible();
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
  if (!await options.isVisible()) await page.getByRole("button", { name: "Browser Test User Admin", exact: true }).click();
  await options.getByRole("link", { name: link, exact: true }).click();
  const close = page.getByRole("button", { name: "Close navigation" });
  if (await close.isVisible()) await close.click();
}

test.beforeEach(async () => {
  test.skip(process.env.AGENTOPS_E2E !== "1", "Requires isolated test-only database and OIDC server");
});

test("signed-in users can create workspaces without platform administration", async ({ page, request }) => {
  await setup(page, request);
  await expect(page.getByRole("link", { name: "Create workspace", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Manage workspaces", exact: true })).toHaveCount(0);
  await page.getByRole("link", { name: "Create workspace", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Create workspace" })).toBeVisible();
  await expect(page.getByText("You’ll be the workspace administrator", { exact: true })).toBeVisible();
  await page.goto("/workspaces/manage");
  await expect(page).toHaveURL(/\/access-denied$/);
  expect((await page.request.get("/api/admin/users?email=member%40example.test")).status()).toBe(403);
});

test("create workspace, manage members, protect final admin and revoke access", async ({ page, request, browser }, info) => {
  const errors: string[] = [];
  page.on("pageerror", e => errors.push(e.message));
  await setup(page, request);
  await request.post("http://localhost:8000/test-provider/register-colleague");
  expect((await (await page.request.get("/api/me/permissions")).json()).platformAdmin).toBe(false);
  await expect(page.getByRole("heading", { name: "Create your first workspace" })).toBeVisible();
  await page.getByRole("link", { name: "Create workspace", exact: true }).click();
  await page.getByLabel("Workspace name", { exact: true }).fill("Bank contract review");
  await page.getByLabel("Description (optional)").fill("Legal project for approved bank contracts and policies.");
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
  await page.getByLabel("Email address", { exact: true }).fill("member@example.test");
  await page.getByRole("combobox", { name: "Role", exact: true }).selectOption("Approver");
  await page.getByRole("button", { name: "Invite", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("Invitation created");
  await expect(page.locator(".invitation-item")).toContainText("Approver · pending");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  await screenshot(page, "members-and-roles", info.project.name);

  // A second real browser context has an actual DB session for the ordinary member.
  const context = await browser.newContext({ baseURL: "http://localhost:3000" });
  try {
    await context.request.post("http://localhost:8000/test-provider/member-session");
    const member = await context.newPage();
    expect((await context.request.get(`/api/workspaces/${wid}/access`)).status()).toBe(403);
    await member.goto("/workspaces");
    await member.getByRole("button", { name: "Accept invitation", exact: true }).click();
    await expect(member).toHaveURL(`/workspaces/${wid}`);
    await expect(member.getByRole("heading", { name: "Bank contract review", exact: true })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("row", { name: /Maya Chen/ })).toContainText("Approver");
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
  const users = await (await page.request.get("/api/admin/users?email=member%40example.test")).json();
  const session = await (await page.request.get("/api/auth/session")).json();
  const result = await page.request.post("/api/workspaces", { headers: { Origin: "http://localhost:3000", "X-CSRF-Token": session.csrfToken }, data: { name: "Independent legal team", administrator_id: users.users[0].id, request_id: crypto.randomUUID() } });
  expect(result.status()).toBe(201);
  const wid = (await result.json()).id;
  await page.goto(`/workspaces/${wid}/settings`);
  await expect(page.getByRole("heading", { name: "Workspace settings" })).toBeVisible();
  expect((await page.request.get(`/api/workspaces/${wid}/access`)).status()).toBe(403);
  await page.goto(`/workspaces/${wid}`);
  await expect(page).toHaveURL(/\/access-denied$/);
});

for (const outcome of ["accepted", "failed"] as const) {
  test(`Resend invitation email ${outcome} has honest status and safe resend`, async ({ page, request }, info) => {
    await setup(page, request);
    await request.post("http://localhost:8000/test-provider/email", { data: { result: outcome } });
    await page.getByRole("link", { name: "Create workspace", exact: true }).click();
    await page.getByLabel("Workspace name", { exact: true }).fill("Invitation email review");
    await page.getByRole("button", { name: "Create workspace", exact: true }).click();
    await page.getByRole("link", { name: "Open workspace", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Invitation email review", exact: true })).toBeVisible();
    await menu(page, "Members & roles");
    await page.getByLabel("Email address", { exact: true }).fill("member@example.test");
    await page.getByRole("button", { name: "Invite", exact: true }).click();
    const status = page.getByRole("status");
    await expect(status).toContainText("Invitation created");
    await expect(status).toContainText(outcome === "accepted" ? "Accepted by Resend" : "Resend rejected");
    await expect(page.getByRole("heading", { name: "Members 1", exact: true })).toBeVisible();
    const emailButton = page.getByRole("button", { name: outcome === "accepted" ? "Resend email to member@example.test" : "Send email to member@example.test", exact: true });
    await emailButton.click();
    await expect(page.locator("main").getByRole("alert")).toContainText("Wait 60 seconds");
    await screenshot(page, `invitation-email-${outcome}`, info.project.name);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  });
}
