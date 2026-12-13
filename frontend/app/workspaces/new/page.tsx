import { redirect } from "next/navigation";
import Shell from "../../../components/Shell";
import { AccountIdentity } from "../../../components/Account";
import { requireSession, serverApi } from "../../../components/server-session";
import { Permissions } from "../../../components/api";
import WorkspaceForm from "../../../components/WorkspaceForm";
export default async function NewWorkspace() {
  const session = await requireSession();
  if (!session.user.onboarded) redirect("/onboarding");
  const permissions = await serverApi<Permissions>("/api/me/permissions");
  if (!permissions.canCreateWorkspace) redirect("/access-denied");
  return <Shell identity={<AccountIdentity session={session}/>}><p className="eyebrow">Platform administrator</p><h1>Create workspace</h1><p className="subtitle">Give your project a clear ownership and access boundary.</p><WorkspaceForm currentUser={{ ...session.user, providers: [] }}/></Shell>;
}
