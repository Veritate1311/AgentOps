import { redirect } from "next/navigation";
import AgentEditor from "../../../../../components/AgentEditor";
import { serverApi } from "../../../../../components/server-session";
export default async function NewAgent({params,searchParams}:{params:Promise<{id:string}>;searchParams:Promise<{kind?:string}>}) {
 const {id}=await params;const query=await searchParams;
 const permission=await serverApi<{canCreate:boolean}>(`/api/workspaces/${id}/agents?limit=1`);
 if(!permission.canCreate)redirect("/access-denied");
 const kind=query.kind==="external"?"external":"native";
 return <><header className="page-heading"><div><p className="eyebrow">Agents / {kind==="native"?"Create":"Register"}</p><h1>{kind==="native"?"Create native agent":"Register external agent"}</h1><p className="subtitle">{kind==="native"?"Define a configuration draft for your workspace.":"Keep your existing runtime. Start with an accurate registry record."}</p></div></header><section className="panel agent-form-panel"><AgentEditor workspaceId={id} kind={kind}/></section></>;
}
