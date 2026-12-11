import Shell from "../../components/Shell";
export default function AccessDenied() {
  return <Shell><p className="eyebrow">Account access</p><h1>Access requires approval</h1><p className="subtitle">Signing in does not automatically grant workspace access.</p><div className="notice"><strong>Contact your administrator</strong>Ask your AgentOps administrator to allow your sign-in identity and assign the appropriate workspace membership. During development, your email must also be on the server’s allowed list.</div><a className="primary" href="/signin">Back to sign in</a></Shell>;
}
