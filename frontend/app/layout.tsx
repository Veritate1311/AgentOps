import type { Metadata } from "next";
import "./tokens.css";
import "./globals.css";
import "./workspaces.css";
export const metadata: Metadata = { title: "AgentOps · Account access", description: "Your agents. One control plane." };
export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body><a className="skip" href="#main">Skip to content</a>{children}</body></html>;
}
