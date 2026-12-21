import ModelCatalog from "../../../../components/ModelCatalog";
export default async function Models({params}:{params:Promise<{id:string}>}) {
  const {id}=await params;
  return <ModelCatalog workspaceId={id}/>;
}
