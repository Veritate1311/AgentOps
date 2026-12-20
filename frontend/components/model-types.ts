export type ModelConnection = {
  id:string;workspaceId:string;name:string;provider:"azure_openai";endpoint:string;apiBaseUrl:string;
  deployment:string;modelLabel:string;credentialReference:string;credentialState:"configured"|"missing"|"not_assigned";
  enabled:boolean;revision:number;canManage:boolean;verification:"not_verified";executionEnabled:false;
};
export type ModelPage = {models:ModelConnection[];total:number;canManage:boolean};
