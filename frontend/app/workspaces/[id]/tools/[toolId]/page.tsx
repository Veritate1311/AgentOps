import ToolDetail from "../../../../../components/ToolDetail";
export default async function ToolPage({params}:{params:Promise<{id:string;toolId:string}>}){const {id,toolId}=await params;return <ToolDetail workspaceId={id} toolId={toolId}/>;}
