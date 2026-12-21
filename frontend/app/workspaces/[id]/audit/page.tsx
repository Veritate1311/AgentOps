import { redirect } from "next/navigation";
// Audit presentation is deferred until agent workflows and its audience are defined.
// The parent workspace layout still enforces account and workspace access.
export default async function AuditPage({params}:{params:Promise<{id:string}>}) {
  const {id} = await params;
  redirect(`/workspaces/${encodeURIComponent(id)}`);
}
