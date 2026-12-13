import Shell from "../../components/Shell";
import Providers from "../../components/Providers";
const messages: Record<string, [string, string]> = {
  failed: ["We couldn’t complete sign-in", "Your request may have expired or been cancelled. Please try again."],
  unavailable: ["Sign-in is temporarily unavailable", "Your administrator may need to configure this provider. Please try again later."],
  expired: ["Your session has expired", "Sign in again to continue. Your saved account details are unchanged."],
  retry: ["Please try signing in again", "Another sign-in completed at the same time. Your account is safe."],
  signedout: ["You’re signed out", "Your AgentOps session has ended."],
};
export default async function SignIn({ searchParams }: { searchParams: Promise<{ error?: string; status?: string }> }) {
  const params = await searchParams;
  const message = messages[params.error || params.status || ""];
  return <Shell><p className="eyebrow">Welcome to AgentOps</p><h1>Sign in to AgentOps</h1><p className="subtitle">Use your work account to continue.</p>{message && <div className="notice" role={params.error ? "alert" : "status"}><strong>{message[0]}</strong>{message[1]}</div>}<Providers/><p className="access-note">New here? Your account is created on your first successful sign-in. Workspace access is managed by your organization.</p><p className="help">Need access? <a href="/access-denied">Contact your administrator</a></p></Shell>;
}
