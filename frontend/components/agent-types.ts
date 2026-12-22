export type AgentKind = "native"|"external";
export type AgentRecord = {
  id:string; workspaceId:string; name:string; description:string; kind:AgentKind; ownerId:string; ownerName:string;
  risk:"low"|"medium"|"high"; tags:string[]; lifecycle:"draft"|"registered"|"archived";
  configuration:Record<string,unknown>; revision:number; latestVersion:number|null; canEdit:boolean;
  hasUnversionedChanges:boolean; createdAt:string; updatedAt:string;
  coverage:"not_connected"|"configuration_only"; executionEnabled:boolean; telemetryVerified:false; policyEnforcement:"not_enforced";
};
export type AgentSnapshot = {name:string;description:string;kind:AgentKind;ownerId:string;risk:string;tags:string[];configuration:Record<string,unknown>};
export type VersionSummary = {id:string;agentId:string;number:number;schemaVersion:number;note:string;createdBy:string;createdAt:string;status:"snapshot";validation:string};
export type VersionRecord = VersionSummary & {snapshot:AgentSnapshot};
export type VersionPage = {versions:VersionSummary[];total:number;nextBefore:number|null};
export const agentDate = (value:string) => new Intl.DateTimeFormat("en-GB",{dateStyle:"medium",timeStyle:"short"}).format(new Date(value));
export function flatten(value:unknown,prefix=""):Record<string,string> {
  if(value!==null && typeof value==="object" && !Array.isArray(value)) return Object.assign({},...Object.entries(value).map(([k,v])=>flatten(v,prefix?`${prefix}.${k}`:k)));
  return {[prefix]:Array.isArray(value)?value.some(item=>item!==null&&typeof item==="object")?JSON.stringify(value,null,2):value.join(", "):String(value??"")};
}
