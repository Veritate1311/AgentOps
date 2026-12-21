import RunInvestigation from "../../../../../components/RunInvestigation";
export default async function RunPage({params}:{params:Promise<{id:string;runId:string}>}) {
 const {id,runId}=await params;
 return <RunInvestigation workspaceId={id} runId={runId}/>;
}
