import { test, expect, Page, APIRequestContext } from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";

async function setup(page:Page, request:APIRequestContext) {
  await request.post("http://localhost:8000/test-provider/reset");
  await page.goto("/signin");
  await page.getByRole("button",{name:"Continue with Google"}).click();
  await expect(page).toHaveURL(/\/onboarding$/);
  await page.getByRole("button",{name:"Continue to workspaces"}).click();
  await page.getByRole("link",{name:"Create workspace",exact:true}).click();
  await page.getByLabel("Workspace name",{exact:true}).fill("AI delivery workspace");
  await page.getByRole("button",{name:"Create workspace",exact:true}).click();
  await page.getByRole("link",{name:"Open workspace",exact:true}).click();
  await expect(page.getByRole("heading",{name:"AI delivery workspace",exact:true})).toBeVisible();
  return new URL(page.url()).pathname.split("/").at(-1)!;
}
async function headers(page:Page) {
  const session=await(await page.request.get("/api/auth/session")).json();
  return {Origin:"http://localhost:3000","X-CSRF-Token":session.csrfToken};
}
async function screenshot(page:Page,name:string,project:string) {
  await fs.mkdir(path.resolve("../docs/evidence/dashboard-audit"),{recursive:true});
  await page.evaluate(()=>{if(document.activeElement instanceof HTMLElement)document.activeElement.blur();window.scrollTo(0,0);});
  await page.screenshot({path:path.resolve(`../docs/evidence/dashboard-audit/${name}-${project}.png`),fullPage:true});
}
test.beforeEach(()=>test.skip(process.env.AGENTOPS_E2E!=="1","Requires isolated full-stack test harness"));

test("real dashboard and scoped audit filters, paging and redacted details",async({page,request},info)=>{
  const errors:string[]=[];page.on("pageerror",e=>errors.push(e.message));
  const wid=await setup(page,request);
  await expect(page.getByLabel("Workspace summary")).toContainText("Active members");
  await expect(page.getByLabel("Workspace summary")).toContainText("Pending invitations");
  await expect(page.getByRole("heading",{name:"Recent activity"})).toBeVisible();
  await expect(page.locator(".activity-feed")).toContainText("Workspace created");
  await screenshot(page,"dashboard",info.project.name);
  const authHeaders=await headers(page);
  for(let i=0;i<27;i++) {
    const r=await page.request.patch(`/api/workspaces/${wid}`,{headers:authHeaders,data:{name:"AI delivery workspace",description:`PRIVATE_AUDIT_TEST_CONTENT_${i}`}});
    expect(r.status()).toBe(200);
  }
  await page.getByRole("link",{name:/^View audit/}).click();
  await expect(page.getByRole("heading",{name:"Audit history"})).toBeVisible();
  await expect(page.getByText("Page 1 · 25 events",{exact:true})).toBeVisible();
  await screenshot(page,"audit-history",info.project.name);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBe(true);
  await page.getByRole("button",{name:"Next page"}).click();
  await expect(page.getByText("Page 2 · 3 events",{exact:true})).toBeVisible();
  await expect(page.getByRole("button",{name:"Next page"})).toBeDisabled();
  await page.getByRole("button",{name:"Previous page"}).click();
  await expect(page.getByText("Page 1 · 25 events",{exact:true})).toBeVisible();
  await page.getByRole("combobox",{name:"Action",exact:true}).selectOption("workspace.update");
  await page.getByRole("combobox",{name:"Result",exact:true}).selectOption("success");
  await page.getByRole("button",{name:"Apply filters"}).click();
  await expect(page.getByText("Page 1 · 25 events",{exact:true})).toBeVisible();
  await page.getByRole("button",{name:/View event/}).first().click();
  const dialog=page.getByRole("dialog");
  await expect(dialog.getByRole("heading",{name:"Event details"})).toBeVisible();
  await expect(dialog).toContainText("Workspace settings changed");
  await expect(dialog).not.toContainText("PRIVATE_AUDIT_TEST_CONTENT");
  const correlation=await dialog.getByText("Correlation ID",{exact:true}).locator("+ dd").innerText();
  await screenshot(page,"event-details",info.project.name);
  await dialog.getByRole("button",{name:"Close",exact:true}).click();
  await page.getByLabel("Correlation ID (optional)").fill(correlation);
  await page.getByRole("button",{name:"Apply filters"}).click();
  await expect(page.getByText("Page 1 · 1 event",{exact:true})).toBeVisible();
  await page.getByLabel("Correlation ID (optional)").fill(crypto.randomUUID());
  await page.getByRole("button",{name:"Apply filters"}).click();
  await expect(page.getByRole("heading",{name:"No matching events"})).toBeVisible();
  await screenshot(page,"audit-empty",info.project.name);
  await page.getByRole("button",{name:"Clear filters"}).click();
  await expect(page.getByText("Page 1 · 25 events",{exact:true})).toBeVisible();
  expect(errors).toEqual([]);
});

test("viewer sees dashboard but cannot read admin evidence; audit failures can retry",async({page,request,browser},info)=>{
  const wid=await setup(page,request);
  await request.post("http://localhost:8000/test-provider/register-colleague");
  const authHeaders=await headers(page);
  const users=await(await page.request.get(`/api/workspaces/${wid}/eligible-users?email=member%40example.test`)).json();
  expect((await page.request.post(`/api/workspaces/${wid}/members`,{headers:authHeaders,data:{user_id:users.users[0].id,role:"Viewer"}})).status()).toBe(201);
  const context=await browser.newContext({baseURL:"http://localhost:3000"});
  try {
    await context.request.post("http://localhost:8000/test-provider/member-session");
    const member=await context.newPage();
    await member.goto(`/workspaces/${wid}`);
    await expect(member.getByRole("heading",{name:"AI delivery workspace",exact:true})).toBeVisible();
    await expect(member.getByLabel("Workspace summary")).not.toContainText("Pending invitations");
    expect((await context.request.get(`/api/workspaces/${wid}/audit`)).status()).toBe(403);
    await member.goto(`/workspaces/${wid}/audit`);
    await expect(member).toHaveURL(/\/access-denied$/);
  } finally {await context.close();}
  let fail=true;
  await page.route(/\/api\/workspaces\/[^/]+\/audit\?/,route=>{
    if(fail){fail=false;return route.fulfill({status:503,contentType:"application/json",body:JSON.stringify({detail:"Temporary audit service failure"})});}
    return route.continue();
  });
  await page.goto(`/workspaces/${wid}/audit`);
  await expect(page.locator("main").getByRole("alert")).toContainText("Temporary audit service failure");
  await screenshot(page,"audit-error",info.project.name);
  await page.getByRole("button",{name:"Retry",exact:true}).click();
  await expect(page.getByRole("table",{name:"Workspace audit events"})).toBeVisible();
  await expect(page.locator("main").getByRole("alert")).toHaveCount(0);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBe(true);
});
