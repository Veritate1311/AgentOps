"use client";
import { useEffect,useRef,useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { api } from "./api";
import { AgentKind,AgentRecord } from "./agent-types";

type Fields={name:string;description:string;owner:string;risk:string;tags:string;instructions:string;model:string;temperature:string;tokens:string;framework:string;platform:string;endpoint:string;capabilities:string[];lifecycle:string};
function values(agent:AgentRecord|undefined):Fields {
  const c=agent?.configuration||{};
  return {name:agent?.name||"",description:agent?.description||"",owner:agent?.ownerId||"",risk:agent?.risk||"low",tags:agent?.tags.join(", ")||"",
    instructions:String(c.instructions||""),model:String(c.model_reference||""),temperature:String(c.temperature??0.2),tokens:String(c.max_output_tokens??2048),
    framework:String(c.framework||""),platform:String(c.platform||""),endpoint:String(c.endpoint||""),capabilities:(c.declared_capabilities as string[])||[],lifecycle:agent?.lifecycle||"draft"};
}
export default function AgentEditor({workspaceId,kind,agent,onSaved,onDirty}:{workspaceId:string;kind:AgentKind;agent?:AgentRecord;onSaved?:(a:AgentRecord)=>void;onDirty?:(v:boolean)=>void}) {
  const [fields,setFields]=useState<Fields>(()=>values(agent));
  const [owners,setOwners]=useState<{id:string;name:string}[]>([]),[step,setStep]=useState(0),[busy,setBusy]=useState(false),[error,setError]=useState("");
  const request=useRef<{body:string;key:string}|null>(null),router=useRouter(),editable=!agent||agent.canEdit;
  const base=`/workspaces/${workspaceId}/agents`;
  useEffect(()=>{api<{owners:{id:string;name:string}[]}>(`/api/workspaces/${workspaceId}/agent-owners`).then(d=>setOwners(d.owners)).catch(()=>setError("Could not load workspace owners. Reload to retry."));},[workspaceId]);
  function change<K extends keyof Fields>(key:K,value:Fields[K]) {setFields({...fields,[key]:value});onDirty?.(true);}
  const ownerOptions=agent&&!owners.some(o=>o.id===agent.ownerId)?[{id:agent.ownerId,name:agent.ownerName},...owners]:owners;
  async function save() {
    setBusy(true);setError("");
    const body={name:fields.name,description:fields.description,kind,owner_id:fields.owner||undefined,risk:fields.risk,
      tags:fields.tags.split(",").map(t=>t.trim()).filter(Boolean),
      ...(kind==="native"?{native:{instructions:fields.instructions,model_reference:fields.model,temperature:Number(fields.temperature),max_output_tokens:Number(fields.tokens)}}:
        {external:{framework:fields.framework,platform:fields.platform,endpoint:fields.endpoint,declared_capabilities:fields.capabilities}})};
    try {
      if(agent) {
        const saved=await api<AgentRecord>(`/api/workspaces/${workspaceId}/agents/${agent.id}`,"PATCH",{...body,expected_revision:agent.revision,lifecycle:fields.lifecycle});
        onDirty?.(false);onSaved?.(saved);
      } else {
        const signature=JSON.stringify(body);
        if(request.current?.body!==signature)request.current={body:signature,key:crypto.randomUUID()};
        const saved=await api<AgentRecord>(`/api/workspaces/${workspaceId}/agents`,"POST",{...body,request_id:request.current.key});
        router.replace(`${base}/${saved.id}`);router.refresh();
      }
    } catch(e){setError(e instanceof Error?e.message:"Could not save the agent.");}finally{setBusy(false);}
  }
  return <form className="agent-editor form" onSubmit={e=>{e.preventDefault();if(!agent&&step<2){setStep(step+1);return;}if(editable)void save();}}>
    {!agent&&<ol className="agent-steps" aria-label="Agent setup progress">{["Basics","Configuration","Review"].map((title,i)=><li key={title} aria-current={step===i?"step":undefined} className={step===i?"current":""}>{i+1}. {title}</li>)}</ol>}
    {(agent||step===0)&&<fieldset disabled={!editable||busy}><legend>Basics</legend><label>Agent name<input required maxLength={100} value={fields.name} onChange={e=>change("name",e.target.value)} placeholder={kind==="native"?"e.g. Contract analysis":"e.g. Legal research service"}/></label><label>Description<textarea maxLength={1000} rows={3} value={fields.description} onChange={e=>change("description",e.target.value)} placeholder="What does this agent help your team do?"/></label><div className="agent-field-grid"><label>Owner<select value={fields.owner} onChange={e=>change("owner",e.target.value)}><option value="">{agent?"Keep current owner":"You (current account)"}</option>{ownerOptions.map(o=><option key={o.id} value={o.id}>{o.name}</option>)}</select></label><label>Risk classification<select value={fields.risk} onChange={e=>change("risk",e.target.value)}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></label></div><label>Tags (optional)<input value={fields.tags} onChange={e=>change("tags",e.target.value)} maxLength={410} placeholder="legal, contracts"/><small>Up to 10 tags, separated by commas. Classification does not enforce a policy.</small></label></fieldset>}
    {(agent||step===1)&&<fieldset disabled={!editable||busy}><legend>{kind==="native"?"Instructions & model":"External integration metadata"}</legend>{kind==="native"?<><label>Instructions<textarea required maxLength={20000} rows={10} value={fields.instructions} onChange={e=>change("instructions",e.target.value)} placeholder="Describe the task, expected output and boundaries."/></label><label>Model deployment reference<input required maxLength={120} value={fields.model} onChange={e=>change("model",e.target.value)} placeholder="e.g. legal-assistant-deployment"/><small>A reference for the future model connection. Saving does not verify model access or make a model call.</small></label><div className="agent-field-grid"><label>Temperature<input type="number" required step="0.1" min="0" max="2" value={fields.temperature} onChange={e=>change("temperature",e.target.value)}/></label><label>Max output tokens<input type="number" required min="1" max="32000" step="1" value={fields.tokens} onChange={e=>change("tokens",e.target.value)}/></label></div></>:<><div className="notice">Registration only. No endpoint is contacted, telemetry verified or external policy enforced.</div><div className="agent-field-grid"><label>Framework (optional)<input maxLength={100} value={fields.framework} onChange={e=>change("framework",e.target.value)} placeholder="e.g. LangGraph, custom Python"/></label><label>Platform (optional)<input maxLength={100} value={fields.platform} onChange={e=>change("platform",e.target.value)} placeholder="e.g. Azure, on-premises"/></label></div><label>Declared endpoint (optional)<input type="url" maxLength={1000} value={fields.endpoint} onChange={e=>change("endpoint",e.target.value)} placeholder="https://agents.example.com/research"/><small>HTTPS only, without credentials, query parameters or fragments. Keep API keys out of this form.</small></label><div><strong>Declared capabilities (not verified)</strong><div className="capability-options">{["traces","usage","evaluation","invocation"].map(c=><label className="checkbox-label" key={c}><input type="checkbox" checked={fields.capabilities.includes(c)} onChange={e=>change("capabilities",e.target.checked?[...fields.capabilities,c]:fields.capabilities.filter(v=>v!==c))}/>{c}</label>)}</div></div></>}</fieldset>}
    {!agent&&step===2&&<section className="agent-review"><h2>Review {kind==="native"?"native agent":"external registration"}</h2><dl className="event-details"><dt>Name</dt><dd>{fields.name}</dd><dt>Description</dt><dd>{fields.description||"—"}</dd><dt>Type</dt><dd>{kind==="native"?"Native draft":"External agent"}</dd><dt>Owner</dt><dd>{ownerOptions.find(o=>o.id===fields.owner)?.name||"You"}</dd><dt>Risk</dt><dd>{fields.risk}</dd><dt>Tags</dt><dd>{fields.tags||"None"}</dd>{kind==="native"?<><dt>Model reference</dt><dd>{fields.model}</dd><dt>Parameters</dt><dd>Temperature {fields.temperature} · {fields.tokens} max output tokens</dd></>:<><dt>Framework / platform</dt><dd>{fields.framework||"Unspecified"} / {fields.platform||"Unspecified"}</dd><dt>Endpoint</dt><dd>{fields.endpoint||"Not supplied"}</dd><dt>Declared capabilities</dt><dd>{fields.capabilities.join(", ")||"None"}</dd></>}</dl>{kind==="native"&&<details><summary>Review instructions</summary><pre className="config-text">{fields.instructions}</pre></details>}<div className="notice">{kind==="native"?"Saving creates a configuration draft. It does not publish, deploy or execute an agent.":"The registry will show Not connected until a verified integration is configured."}</div></section>}
    {agent&&<fieldset disabled={!editable||busy}><legend>Lifecycle</legend><label>Agent state<select value={fields.lifecycle} onChange={e=>change("lifecycle",e.target.value)}><option value={kind==="native"?"draft":"registered"}>{kind==="native"?"Draft":"Registered"}</option><option value="archived">Archived</option></select><small>Archiving preserves configuration and version history. This registry has no active deployment to stop.</small></label></fieldset>}
    {error&&<div className="notice" role="alert">{error}</div>}
    <div className="button-row">{!agent&&step>0&&<button type="button" className="secondary" onClick={()=>{setError("");setStep(step-1);}} disabled={busy}>Back</button>}{editable&&<button className="primary" disabled={busy}>{busy?"Saving…":agent?"Save configuration":step<2?"Continue":kind==="native"?"Save draft":"Register agent"}</button>}{!agent&&<Link className="secondary" href={base}>Cancel</Link>}</div>
    {!editable&&<p className="notice">Your role permits viewing this configuration. An Admin or Agent developer can edit it.</p>}
  </form>;
}
