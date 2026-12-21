import {test,expect,Page,APIRequestContext} from "@playwright/test";
import fs from "node:fs/promises";
import path from "node:path";
async function setup(page:Page,request:APIRequestContext,mode="success") {
 await request.post("http://localhost:8000/test-provider/reset");await page.goto("/signin");
 await page.getByRole("button",{name:"Continue with Google"}).click();await expect(page).toHaveURL(/\/onboarding$/);
 await page.getByRole("button",{name:"Continue to workspaces"}).click();await page.getByRole("link",{name:"Create workspace",exact:true}).click();
 await page.getByLabel("Workspace name",{exact:true}).fill("Legal Playground");await page.getByRole("button",{name:"Create workspace",exact:true}).click();
 await page.getByRole("link",{name:"Open workspace",exact:true}).click();await expect(page.getByRole("heading",{name:"Legal Playground",exact:true})).toBeVisible();
 const wid=new URL(page.url()).pathname.split("/").at(-1)!;
 await request.post("http://localhost:8000/test-provider/playground-mode",{data:{workspaceId:wid,mode}});
 const auth=await(await page.request.get("/api/auth/session")).json(),headers={Origin:"http://localhost:3000","X-CSRF-Token":auth.csrfToken};
 const model=await page.request.post(`/api/workspaces/${wid}/models`,{headers,data:{name:"Legal test model",endpoint:"https://legal-browser.openai.azure.com",deployment:"legal-chat",credential_reference:"browser-model",request_id:crypto.randomUUID()}});
 expect(model.status()).toBe(201);
 const agent=await page.request.post(`/api/workspaces/${wid}/agents`,{headers,data:{name:"Contract reviewer",kind:"native",native:{instructions:"Review contract evidence and cite clauses.",model_connection_id:(await model.json()).id},request_id:crypto.randomUUID()}});expect(agent.status()).toBe(201);
 const version=await page.request.post(`/api/workspaces/${wid}/agents/${(await agent.json()).id}/versions`,{headers,data:{expected_revision:1,request_id:crypto.randomUUID()}});expect(version.status()).toBe(201);
 await page.goto(`/workspaces/${wid}/playground`);await expect(page.getByRole("heading",{name:"Playground",exact:true})).toBeVisible();
 if(mode!=="disabled")await page.getByRole("combobox",{name:"Configuration",exact:true}).selectOption((await version.json()).version.id);
 await page.getByRole("button",{name:"New session",exact:true}).click();await expect(page.getByRole("heading",{name:"Ready for a test prompt",exact:true})).toBeVisible();
 return {wid,headers};
}
async function shot(page:Page,name:string,project:string) {
 await fs.mkdir(path.resolve("../docs/evidence/playground"),{recursive:true});
 await page.evaluate(()=>{if(document.activeElement instanceof HTMLElement)document.activeElement.blur();window.scrollTo(0,0);});
 await page.screenshot({path:path.resolve(`../docs/evidence/playground/${name}-${project}.png`),fullPage:true});
}
test.beforeEach(()=>test.skip(process.env.AGENTOPS_E2E!=="1","Requires isolated full-stack provider harness"));
test("Playground streams through LangGraph, records results, reloads history and cancels",async({page,request},info)=>{
 const errors:string[]=[];page.on("pageerror",e=>errors.push(e.message));
 const {wid}=await setup(page,request);
 await page.getByLabel("Test message",{exact:true}).fill("Review the governing law clause.");await page.getByRole("button",{name:"Send message",exact:true}).click();
 await expect(page.getByLabel("Conversation",{exact:true})).toContainText("contract evidence");
 await expect(page.getByLabel("Conversation",{exact:true})).toContainText("completed");
 await expect(page.locator(".playground-inspector")).toContainText("63");
 await shot(page,"completed",info.project.name);
 await page.reload();await page.getByRole("navigation",{name:"Playground sessions",exact:true}).getByRole("button").first().click();
 await expect(page.getByLabel("Conversation",{exact:true})).toContainText("governing law clause");
 await request.post("http://localhost:8000/test-provider/playground-mode",{data:{workspaceId:wid,mode:"slow"}});
 await page.getByLabel("Test message",{exact:true}).fill("Test cancellation.");await page.getByRole("button",{name:"Send message",exact:true}).click();
 await expect(page.getByRole("button",{name:"Cancel run",exact:true})).toBeVisible();
 const debugSession=(await(await page.request.get(`/api/workspaces/${wid}/playground`)).json()).sessions[0].id;
 await expect.poll(async()=>{const d=await(await page.request.get(`/api/workspaces/${wid}/playground/sessions/${debugSession}`)).json();return d.runs.at(-1).output;}).toContain("I reviewed the supplied");
 await expect(page.locator(".playground-turn").last()).toContainText("I reviewed the supplied");await shot(page,"streaming",info.project.name);
 await page.getByRole("button",{name:"Cancel run",exact:true}).click();
 await expect(page.getByLabel("Conversation",{exact:true})).toContainText("cancelled");
 await request.post("http://localhost:8000/test-provider/playground-mode",{data:{workspaceId:wid,mode:"error"}});
 await page.getByLabel("Test message",{exact:true}).fill("Test provider failure.");await page.getByRole("button",{name:"Send message",exact:true}).click();
 await expect(page.getByLabel("Conversation",{exact:true})).toContainText("provider request failed");
 expect(await page.locator("body").innerText()).not.toContain("TEST PRIVATE");
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBe(true);expect(errors).toEqual([]);
});
test("Playground cannot execute while live usage is disabled",async({page,request},info)=>{
 await setup(page,request,"disabled");
 await expect(page.getByText(/Live execution is disabled/)).toBeVisible();await expect(page.getByRole("button",{name:"Send message",exact:true})).toBeDisabled();
 await shot(page,"disabled",info.project.name);
});
