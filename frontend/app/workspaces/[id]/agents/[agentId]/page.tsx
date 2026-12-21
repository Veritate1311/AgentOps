import AgentDetail from "../../../../../components/AgentDetail";
import { AgentRecord } from "../../../../../components/agent-types";
import { serverApi } from "../../../../../components/server-session";
export default async function Agent({params}:{params:Promise<{id:string;agentId:string}>}) {
 const {id,agentId}=await params;
 const agent=await serverApi<AgentRecord>(`/api/workspaces/${encodeURIComponent(id)}/agents/${encodeURIComponent(agentId)}`);
 return <AgentDetail key={agent.id} initial={agent}/>;
}
