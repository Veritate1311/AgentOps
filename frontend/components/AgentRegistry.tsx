"use client";
import Link from "next/link";
import { useEffect,useState } from "react";
import { useRouter } from "next/navigation";
import { api,ApiError } from "./api";
import { AgentRecord } from "./agent-types";
const initial={search:"",kind:"",lifecycle:"",risk:"",mine:false};
export default function AgentRegistry({workspaceId,userId}:{workspaceId:string;userId:string}) {
  const [draft,setDraft]=useState(initial),[filters,setFilters]=useState(initial);
  const [offset,setOffset]=useState(0),[data,setData]=useState<{agents:AgentRecord[];total:number;canCreate:boolean}|null>(null);
  const [error,setError]=useState(""),[retry,setRetry]=useState(0);
  const router=useRouter(),base=`/workspaces/${workspaceId}/agents`;
  useEffect(()=>{
    let active=true;setError("");setData(null);
    const p=new URLSearchParams({limit:"25",offset:String(offset),search:filters.search});
    for(const key of ["kind","lifecycle","risk"] as const)if(filters[key])p.set(key,filters[key]);
    if(filters.mine)p.set("owner_id",userId);
    api<{agents:AgentRecord[];total:number;canCreate:boolean}>(`/api/workspaces/${workspaceId}/agents?${p}`).then(d=>{if(active)setData(d);}).catch(e=>{
      if(!active)return;if(e instanceof ApiError&&e.status===403)router.replace("/access-denied");else setError(e instanceof Error?e.message:"Could not load agents.");
    });return()=>{active=false;};
  },[workspaceId,userId,filters,offset,retry,router]);
  return <><header className="page-heading"><div><p className="eyebrow">Agent registry</p><h1>Agents</h1><p className="subtitle">Create native agents or register agents your team already runs.</p></div>{data?.canCreate&&<div className="button-row"><Link className="primary" href={`${base}/new`}>＋ Create agent</Link><Link className="secondary" href={`${base}/new?kind=external`}>Register external agent</Link></div>}</header>
    <section className="panel"><form className="registry-filters" onSubmit={e=>{e.preventDefault();setOffset(0);setFilters({...draft});}}>
      <label>Search agents<input value={draft.search} maxLength={100} placeholder="Search by agent name" onChange={e=>setDraft({...draft,search:e.target.value})}/></label>
      <label>Type<select value={draft.kind} onChange={e=>setDraft({...draft,kind:e.target.value})}><option value="">All types</option><option value="native">Native</option><option value="external">External</option></select></label>
      <label>Lifecycle<select value={draft.lifecycle} onChange={e=>setDraft({...draft,lifecycle:e.target.value})}><option value="">All states</option><option value="draft">Draft</option><option value="registered">Registered</option><option value="archived">Archived</option></select></label>
      <label>Risk<select value={draft.risk} onChange={e=>setDraft({...draft,risk:e.target.value})}><option value="">All risks</option><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></label>
      <label className="checkbox-label"><input type="checkbox" checked={draft.mine} onChange={e=>setDraft({...draft,mine:e.target.checked})}/>Owned by me</label>
      <div className="button-row"><button className="secondary">Apply filters</button><button type="button" className="text-button" onClick={()=>{setDraft(initial);setFilters({...initial});setOffset(0);}}>Clear filters</button></div>
    </form>
    {error&&<div className="notice" role="alert">{error}<button className="secondary" onClick={()=>setRetry(retry+1)}>Retry</button></div>}
    {!data&&!error&&<p className="loading" role="status"><span className="spinner"/>Loading your agents…</p>}
    {data&&<><div className="section-heading registry-count"><h2>{data.total} {data.total===1?"agent":"agents"}</h2><span className="muted small-copy">Workspace-wide registry</span></div>{!data.agents.length?<div className="agent-empty"><span className="agent-symbol" aria-hidden="true">◇</span><h2>{data.total===0&&filters===initial?"Your agents start here":"No agents found"}</h2><p>Create a configuration-based native agent or register an external agent. Try clearing filters if you expected a match.</p>{data.canCreate&&<Link className="primary" href={`${base}/new`}>Create your first agent</Link>}</div>:<div className="table-scroll agent-table"><table><caption className="sr-only">Workspace agents</caption><thead><tr><th>Agent</th><th>Type</th><th>Owner</th><th>Lifecycle</th><th>Version</th><th>Coverage</th><th>Open</th></tr></thead><tbody>{data.agents.map(a=><tr key={a.id}><td><Link className="agent-name" href={`${base}/${a.id}`}>{a.name}</Link><span className="agent-description">{a.description||"No description"}</span><small>{a.risk} risk{a.tags.length?` · ${a.tags.join(", ")}`:""}</small></td><td><span className="role-badge">{a.kind==="native"?"Native":"External"}</span></td><td>{a.ownerName}</td><td className="capitalize">{a.lifecycle}</td><td>{a.latestVersion?`v${a.latestVersion}`:"Unversioned"}</td><td>{a.kind==="external"?"Not connected":"Configuration only"}</td><td><Link className="secondary" href={`${base}/${a.id}`}>Open agent<span className="sr-only"> {a.name}</span></Link></td></tr>)}</tbody></table></div>}
    {data.total>25&&<div className="audit-pagination"><span>Showing {offset+1}–{Math.min(offset+25,data.total)} of {data.total}</span><div className="button-row"><button className="secondary" disabled={offset===0} onClick={()=>setOffset(Math.max(0,offset-25))}>Previous agents</button><button className="secondary" disabled={offset+25>=data.total} onClick={()=>setOffset(offset+25)}>Next agents</button></div></div>}</>}
    </section><p className="small-copy muted">External registration records ownership and declared capabilities. Telemetry and policy enforcement require a verified integration.</p></>;
}
