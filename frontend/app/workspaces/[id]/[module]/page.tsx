import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { findProductModule } from "../../../../components/product-modules";
import { serverApi } from "../../../../components/server-session";
import { WorkspaceInfo } from "../../../../components/api";

export default async function ModulePage({ params }: { params: Promise<{ id: string; module: string }> }) {
  const { id, module: slug } = await params;
  const module = findProductModule(slug);
  if (!module) notFound();
  const workspace = await serverApi<WorkspaceInfo>(`/api/workspaces/${encodeURIComponent(id)}`);
  if (!workspace.canEnter) redirect("/access-denied");
  return <>
    <header className="page-heading">
      <div><p className="eyebrow">Platform modules</p><h1>{module.label}</h1><p className="subtitle">{module.summary}</p></div>
      <span className="role-badge">{module.status === "Next" ? "Next feature" : module.status === "Partial" ? "Versions available · deployments planned" : "Planned"}</span>
    </header>
    <div className="module-overview">
      <section className="panel">
        <h2>{module.status === "Partial" ? "Available and planned capabilities" : "Planned capabilities"}</h2>
        <ul className="module-capabilities">{module.capabilities.map(capability => <li key={capability}>{capability}</li>)}</ul>
        <p className="notice">{module.status === "Partial" ? "Agent configuration snapshots are working. Deployment actions are not implemented yet." : "This module is visible for planning. Its operational features are not implemented yet."}</p>
      </section>
      <section className="panel">
        <h2>Next development step</h2><p className="module-copy">{module.next}</p>
        <h3>Dependencies</h3><p className="module-copy muted">{module.dependency}</p>
        <div className="button-row"><Link className="secondary" href={`/workspaces/${id}/agents`}>{slug === "deployments" ? "Open agents & version history" : "Open agent registry"}</Link></div>
      </section>
    </div>
    <section className="panel module-progress"><h2>Working today</h2><p className="module-copy">Authentication, workspaces, members, role permissions and invitation flows are implemented. Agents & Registry supports native drafts, external metadata, editing, archiving and immutable version comparison.</p><p className="small-copy muted">Audit presentation remains deferred. Workspace settings and members are available from your account menu.</p></section>
  </>;
}
