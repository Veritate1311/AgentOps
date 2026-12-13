import { redirect } from "next/navigation";
import Shell from "../../components/Shell";
import { AccountIdentity } from "../../components/Account";
import Workspaces from "../../components/Workspaces";
import { requireSession } from "../../components/server-session";
export default async function WorkspaceAccess() {
  const session = await requireSession();
  if (!session.user.onboarded) redirect("/onboarding");
  return <Shell identity={<AccountIdentity session={session}/>}><div className="steps"><span>✓ · Profile</span><span className="line"/><span className="active">2 · Workspace</span></div><h1>Choose your workspace</h1><p className="subtitle">Create a workspace or open one you belong to.</p><Workspaces/></Shell>;
}
