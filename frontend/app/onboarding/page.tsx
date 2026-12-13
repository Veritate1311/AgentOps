import { redirect } from "next/navigation";
import Shell from "../../components/Shell";
import { requireSession } from "../../components/server-session";
import { AccountIdentity, ProfileForm } from "../../components/Account";
export default async function Onboarding() {
  const session = await requireSession();
  if (session.user.onboarded) redirect("/workspaces");
  return <Shell identity={<AccountIdentity session={session}/>}><div className="steps"><span className="active">1 · Profile</span><span className="line"/><span>2 · Workspace</span></div><h1>Complete your profile</h1><p className="subtitle">Confirm your details before choosing a workspace.</p><ProfileForm session={session}/></Shell>;
}
