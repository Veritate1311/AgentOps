import AgentRegistry from "../../../../components/AgentRegistry";
import { requireSession } from "../../../../components/server-session";
export default async function Agents({params}:{params:Promise<{id:string}>}) {
 const {id}=await params;const session=await requireSession();
 return <AgentRegistry workspaceId={id} userId={session.user.id}/>;
}
