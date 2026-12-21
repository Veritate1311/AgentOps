import ToolCatalog from "../../../../components/ToolCatalog";
export default async function ToolsPage({params}:{params:Promise<{id:string}>}){const {id}=await params;return <ToolCatalog workspaceId={id}/>;}
