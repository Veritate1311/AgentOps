import {redirect} from "next/navigation";
import ToolEditor from "../../../../../components/ToolEditor";
import {serverApi} from "../../../../../components/server-session";
import {WorkspaceInfo} from "../../../../../components/api";
export default async function NewTool({params}:{params:Promise<{id:string}>}){const {id}=await params;const w=await serverApi<WorkspaceInfo>(`/api/workspaces/${encodeURIComponent(id)}`);if(!w.canManage||!w.canEnter)redirect("/access-denied");return <><header className="page-heading"><div><p className="eyebrow">Tools &amp; Integrations</p><h1>Register tool</h1><p className="subtitle">Define a capability before granting access to agents.</p></div></header><section className="panel"><ToolEditor workspaceId={id}/></section></>;}
