"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "./api";
import { AuditEvent, actions, actionLabel, eventTime, resultLabel } from "./activity";
import { roleLabel } from "./roles";

type Filters = {action:string; result:string; days:string; correlation:string};
type Applied = Filters & {since:string; until:string};
type Page = {events:AuditEvent[]; nextCursor:string|null};
const defaults:Filters = {action:"",result:"",days:"7",correlation:""};
function applyWindow(filters:Filters):Applied {
  const until = new Date();
  return {...filters, until:until.toISOString(), since:filters.days ? new Date(until.getTime()-Number(filters.days)*86400000).toISOString() : ""};
}
export default function AuditViewer({workspaceId}:{workspaceId:string}) {
  const [draft,setDraft] = useState<Filters>(defaults);
  const [filters,setFilters] = useState<Applied>(() => applyWindow(defaults));
  const [cursors,setCursors] = useState<(string|null)[]>([null]);
  const [data,setData] = useState<Page|null>(null);
  const [error,setError] = useState("");
  const [revision,setRevision] = useState(0);
  const [selected,setSelected] = useState<AuditEvent|null>(null);
  const [detailBusy,setDetailBusy] = useState(false);
  const [copied,setCopied] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const router = useRouter();
  const cursor = cursors.at(-1);
  const base = `/api/workspaces/${encodeURIComponent(workspaceId)}/audit`;
  useEffect(() => {
    let active = true;
    setData(null); setError("");
    const query = new URLSearchParams({limit:"25",until:filters.until});
    if(filters.since) query.set("since",filters.since);
    if(filters.action) query.set("action",filters.action);
    if(filters.result) query.set("result",filters.result);
    if(filters.correlation.trim()) query.set("correlation_id",filters.correlation.trim());
    if(cursor) query.set("cursor",cursor);
    api<Page>(`${base}?${query}`).then(value => {if(active) setData(value);}).catch(e => {
      if(!active) return;
      if(e instanceof ApiError && e.status === 403) router.replace("/access-denied");
      else setError(e instanceof Error ? e.message : "Could not load audit history.");
    });
    return () => {active=false;};
  },[base,filters,cursor,revision,router]);
  useEffect(() => {if(selected && !dialog.current?.open) dialog.current?.showModal();},[selected]);
  function refresh(next:Filters=draft) {setCursors([null]);setFilters(applyWindow(next));}
  async function openEvent(id:string) {
    setDetailBusy(true);setError("");setCopied("");
    try {setSelected(await api<AuditEvent>(`${base}/${id}`));}
    catch(e) {
      setSelected(null);
      if(e instanceof ApiError && e.status === 403) {setData(null);router.replace("/access-denied");}
      else setError(e instanceof Error ? e.message : "Could not load this event.");
    } finally {setDetailBusy(false);}
  }
  return <><section className="panel audit-panel"><form className="audit-filters" onSubmit={e => {e.preventDefault();refresh();}}>
    <label>Action<select value={draft.action} onChange={e=>setDraft({...draft,action:e.target.value})}><option value="">All actions</option>{Object.entries(actions).map(([value,label])=><option value={value} key={value}>{label}</option>)}</select></label>
    <label>Result<select value={draft.result} onChange={e=>setDraft({...draft,result:e.target.value})}><option value="">All results</option>{["success","denied","accepted","failed","unknown","restricted","last_admin_protected","rate_limited"].map(r=><option value={r} key={r}>{resultLabel(r)}</option>)}</select></label>
    <label>Period<select value={draft.days} onChange={e=>setDraft({...draft,days:e.target.value})}><option value="1">Last 24 hours</option><option value="7">Last 7 days</option><option value="30">Last 30 days</option><option value="">All recorded history</option></select></label>
    <label className="correlation-filter">Correlation ID (optional)<input value={draft.correlation} onChange={e=>setDraft({...draft,correlation:e.target.value})} maxLength={36} placeholder="Paste a request correlation ID" pattern="[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}"/></label>
    <div className="button-row"><button className="primary" type="submit">Apply filters</button><button className="secondary" type="button" onClick={()=>{setDraft(defaults);refresh(defaults);}}>Clear filters</button></div>
  </form><div className="section-heading audit-table-heading"><h2>Events</h2><button className="secondary" type="button" onClick={()=>{refresh(filters);setRevision(revision+1);}}>Refresh</button></div>
  <p className="muted small-copy">Workspace administrative events · times in UTC · sensitive payloads are excluded</p>
  {error && <div className="notice" role="alert">{error}<button className="secondary" onClick={()=>setRevision(revision+1)}>Retry</button></div>}
  {!data && !error && <p className="loading" role="status"><span className="spinner"/>Loading audit history…</p>}
  {data && data.events.length===0 && <div className="activity-empty" role="status"><h3>No matching events</h3><p>Try another period or clear your filters. Only events attributed to this workspace are shown.</p></div>}
  {data && data.events.length>0 && <><div className="table-scroll audit-table"><table><caption className="sr-only">Workspace audit events</caption><thead><tr><th>Time (UTC)</th><th>Actor</th><th>Action</th><th>Result</th><th>Details</th></tr></thead><tbody>{data.events.map(e=><tr key={e.id}><td><time dateTime={e.createdAt}>{eventTime(e.createdAt)}</time></td><td>{e.actorName}</td><td>{actionLabel(e.action)}</td><td><span className="role-badge">{resultLabel(e.result)}</span></td><td><button className="secondary" disabled={detailBusy} onClick={()=>openEvent(e.id)}>View event<span className="sr-only"> {e.id}</span></button></td></tr>)}</tbody></table></div><div className="audit-pagination"><span>Page {cursors.length} · {data.events.length} {data.events.length===1 ? "event" : "events"}</span><div className="button-row"><button className="secondary" disabled={cursors.length===1} onClick={()=>setCursors(cursors.slice(0,-1))}>Previous page</button><button className="secondary" disabled={!data.nextCursor} onClick={()=>setCursors([...cursors,data.nextCursor])}>Next page</button></div></div></>}
  </section><dialog className="audit-dialog" ref={dialog} onClose={()=>setSelected(null)} aria-labelledby="audit-event-title">{selected && <><div className="section-heading"><h2 id="audit-event-title">Event details</h2><button className="secondary" onClick={()=>dialog.current?.close()}>Close</button></div><p className="subtitle">{actionLabel(selected.action)}</p><dl className="event-details"><dt>Result</dt><dd>{resultLabel(selected.result)}</dd><dt>Time (UTC)</dt><dd>{eventTime(selected.createdAt)}</dd><dt>Actor</dt><dd>{selected.actorName}</dd><dt>Actor ID</dt><dd>{selected.actorId || "Not recorded"}</dd><dt>Event ID</dt><dd>{selected.id}</dd><dt>Workspace ID</dt><dd>{selected.workspaceId}</dd><dt>Correlation ID</dt><dd>{selected.correlationId || "Not recorded"}</dd>{selected.resourceId && <><dt>Resource ID</dt><dd>{selected.resourceId}</dd></>}{Object.entries(selected.references).map(([key,value])=><div className="detail-pair" key={key}><dt>{key.replaceAll("_"," ")}</dt><dd>{value}</dd></div>)}</dl>
    {selected.fieldsChanged.length>0 && <p className="small-copy">Fields changed: {selected.fieldsChanged.join(", ")}. Text contents are excluded from this viewer.</p>}
    {Object.entries(selected.changes).filter(([,value])=>Object.keys(value).length>0).map(([side,value])=><p key={side}><strong>{side==="before"?"Previous access":"Updated access"}: </strong>{Object.entries(value).map(([key,val])=>key==="role"?roleLabel(val):val).join(" · ")}</p>)}
    {selected.correlationId && <button className="secondary" onClick={async()=>{try{await navigator.clipboard.writeText(selected.correlationId!);setCopied("Correlation ID copied");}catch{setCopied("Select and copy the correlation ID above.");}}}>Copy correlation ID</button>}{copied && <p role="status">{copied}</p>}
  </>}</dialog></>;
}
