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

test("workspace dashboard defers audit presentation while backend recording continues",async({page,request},info)=>{
  const wid=await setup(page,request);
  await expect(page.getByLabel("Workspace summary")).toContainText("Active members");
  await expect(page.getByRole("heading",{name:"Your workspace",exact:true})).toBeVisible();
  await expect(page.getByRole("link",{name:/audit/i})).toHaveCount(0);
  await expect(page.getByRole("heading",{name:"Recent activity"})).toHaveCount(0);
  const authHeaders=await headers(page);
  expect((await page.request.patch(`/api/workspaces/${wid}`,{headers:authHeaders,data:{name:"AI delivery workspace",description:"Updated project"}})).status()).toBe(200);
  const evidence=await(await page.request.get(`/api/workspaces/${wid}/audit?action=workspace.update`)).json();
  expect(evidence.events.length).toBe(1);
  await page.goto(`/workspaces/${wid}/audit`);
  await expect(page).toHaveURL(`/workspaces/${wid}`);
  await expect(page.getByRole("heading",{name:"Audit history"})).toHaveCount(0);
  await screenshot(page,"dashboard-deferred-audit",info.project.name);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBe(true);
});

test("members retain dashboard access without administrative data or audit navigation",async({page,request,browser})=>{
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
    await expect(member.getByRole("heading",{name:"Your workspace",exact:true})).toBeVisible();
    await expect(member.getByLabel("Workspace summary")).not.toContainText("Pending invitations");
    await expect(member.getByRole("link",{name:/audit/i})).toHaveCount(0);
    expect((await context.request.get(`/api/workspaces/${wid}/audit`)).status()).toBe(403);
    await member.goto(`/workspaces/${wid}/audit`);
    await expect(member).toHaveURL(`/workspaces/${wid}`);
  } finally {await context.close();}
});
