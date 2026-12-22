import {notFound} from "next/navigation";
import Playground from "../../../../components/Playground";
export default async function PlaygroundPage({params,searchParams}:{params:Promise<{id:string}>;searchParams:Promise<{session?:string|string[]}>}) {
  const {id}=await params;const {session}=await searchParams;
  if(session&&(typeof session!=="string"||! /^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$/.test(session)))notFound();
  return <Playground key={id} workspaceId={id} initialSessionId={typeof session==="string"?session:undefined}/>;
}
