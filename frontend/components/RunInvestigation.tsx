"use client";
import Link from "next/link";
import {useEffect,useState} from "react";
import {useRouter} from "next/navigation";
import {api,ApiError} from "./api";
import {RunDetail,duration,runTime,runErrors} from "./run-types";
import KnowledgeRunCitations from "./KnowledgeRunCitations";
export default function RunInvestigation({workspaceId,runId}:{workspaceId:string;runId:string}) {
 const [data,setData]=useState<RunDetail|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState("");const router=useRouter();
 async function load(){setLoading(true);setError("");try{setData(await api<RunDetail>(`/api/workspaces/${workspaceId}/runs/${encodeURIComponent(runId)}`));}catch(e){setData(null);if(e instanceof ApiError&&e.status===403)router.replace("/access-denied");else setError(e instanceof ApiError&&e.status===404?"Run not found or unavailable to this account.":e instanceof Error?e.message:"Run details unavailable.");}finally{setLoading(false);}}
 useEffect(()=>{void load();},[workspaceId,runId]);
 const run=data?.run;
 return <><Link href={`/workspaces/${workspaceId}/runs`}>← All runs</Link><header className="page-heading run-detail-heading"><div><p className="eyebrow">Native run investigation</p><h1>Run details</h1><p className="subtitle">Recorded execution evidence for your account.</p></div><button className="secondary" disabled={loading} onClick={()=>void load()}>Refresh run</button></header>
 {loading?<p role="status">Loading run details…</p>:error?<p className="notice" role="alert">{error}</p>:run&&data&&<>
 <section className="panel"><div className="section-heading"><h2>{run.agentName}</h2><span className="role-badge capitalize">{run.status}</span></div><p className="run-identifier">Run {run.id}</p><div className="button-row"><Link className="secondary" href={`/workspaces/${workspaceId}/playground?session=${encodeURIComponent(run.sessionId)}`}>Open Playground session</Link><Link className="secondary" href={`/workspaces/${workspaceId}/agents/${run.agentId}`}>Open agent</Link></div>{run.errorCode&&<p className="notice run-error">{runErrors[run.errorCode]||"This run did not complete successfully."}</p>}{run.usage.truncated&&<p className="notice">The provider reached the output-token limit; the response may be incomplete.</p>}</section>
 <div className="run-investigation-grid"><section className="panel"><h2>Execution</h2><dl className="event-details"><dt>Source</dt><dd>Native Playground</dd><dt>Actor</dt><dd>{data.actor.name}</dd><dt>Configuration</dt><dd>{run.version?`Version v${run.version}`:`Draft revision ${run.agentRevision}`}</dd><dt>Deployment</dt><dd>{run.modelDeployment}</dd><dt>Connection revision</dt><dd>{data.connectionRevision}</dd><dt>Session</dt><dd>{data.sessionTitle} · {run.sessionId}</dd><dt>Duration</dt><dd>{run.durationMs===null&&run.status==="running"?"In progress":duration(run.durationMs)}</dd><dt>Automatic retries</dt><dd>{data.automaticRetries} · disabled by runtime policy</dd></dl></section>
 <section className="panel"><h2>Usage &amp; coverage</h2><dl className="event-details"><dt>Input tokens</dt><dd>{run.usage.inputTokens??"Unknown"}</dd><dt>Output tokens</dt><dd>{run.usage.outputTokens??"Unknown"}</dd><dt>Total tokens</dt><dd>{run.usage.totalTokens??"Unknown"}</dd><dt>Cost</dt><dd>Not calculated</dd><dt>Span traces</dt><dd>Not collected</dd></dl><p className="small-copy muted">Usage is reported by the provider when available. This view does not establish external-agent telemetry or policy enforcement.</p></section></div>
 <KnowledgeRunCitations workspaceId={workspaceId} citations={run.citations}/>
 <section className="panel run-timeline"><h2>Execution timeline</h2><ol>{data.timeline.map(event=><li key={event.event}><strong>{event.event}</strong><time dateTime={event.at}>{runTime(event.at)}</time></li>)}</ol><p className="small-copy muted">These are persisted run lifecycle timestamps. Model, tool and retrieval spans are not recorded yet.</p></section>
 <div className="run-investigation-grid"><section className="panel"><h2>Input</h2><pre className="config-text run-content">{run.prompt}</pre></section><section className="panel"><h2>{run.status==="completed"?"Output":"Recorded output"}</h2><pre className="config-text run-content">{run.output||"No output was recorded."}</pre></section></div>
 </>}
 </>;
}
