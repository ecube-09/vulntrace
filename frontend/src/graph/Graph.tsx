import {useMemo, useState} from 'react'
import WitnessOverlay from './WitnessOverlay'
import ArchitectureChanges from './ArchitectureChanges'
import {type Snapshot, request, useRecord} from '../shared'
import {buildGraph, cid, rid, mappedTests, type Component, type Link, type Impact, type Mapping, type Requirement, type Vertex} from './model'
import Explorer from './Explorer'
import type {SyntaxLink,Finding} from './model'
import './graph.css'

type History = {impact:{id:number; base_id:number; target_id:number}[]; verification_runs:{id:string;created_at:string}[]; scans:{id:number}[]; evidence:{id:number; invariant_id:number; version:number; test_id:number; outcome:string}[]}
type Run = {id:string;target_id:number;report:{checks:{test_id:number;node:string;dispatch?:{profiled:boolean;limited:boolean;unmatched:number;edges:{caller:number;callee:number;path:string;line:number;events:number}[]}}[]}}
const url = (sid:number, impact?:number) => `/graph?sid=${sid}${impact ? `&impact=${impact}` : ''}`
const source = (sid:number,c:Component) => `/inspect/${sid}/source?${new URLSearchParams({path:c.path,line:String(c.line_start)})}`
const readable = (kind:string) => kind.replaceAll('_',' ')

export default function Graph({snapshots}:{snapshots:Snapshot[]}) {
  const query = new URLSearchParams(window.location.search)
  const snapshot = query.has('sid') ? snapshots.find(s=>String(s.id)===query.get('sid')) : snapshots[0]
  if (!snapshot) return <section className="panel empty">{snapshots.length ? 'Snapshot not found.' : 'No snapshots indexed.'}</section>
  return <Workspace key={`${snapshot.id}:${query.get('impact')}`} snapshot={snapshot} snapshots={snapshots} reportId={query.get('impact')} initialComponent={query.get('component')}/>
}

function Workspace({snapshot,snapshots,reportId,initialComponent}:{snapshot:Snapshot; snapshots:Snapshot[]; reportId:string|null; initialComponent:string|null}) {
  const sid = snapshot.id
  const path = `/api/snapshots/${sid}`
  const components = useRecord<Component[]>(`${path}/components`)
  const files = useRecord<{path:string}[]>(`${path}/files`)
  const syntax = useRecord<{edges:SyntaxLink[];limited:boolean;skipped:string[]}>(!reportId ? `${path}/structure` : null)
  const requirements = useRecord<Requirement[]>(`/api/repositories/${snapshot.repository_id}/invariants`)
  const mappings = useRecord<Mapping[]>(`${path}/mappings`)
  const history = useRecord<History>(`${path}/history`)
  const [runId,setRunId] = useState(new URLSearchParams(location.search).get('run')??'')
  const run=useRecord<Run>(runId && !reportId ? `/api/verification-runs/${encodeURIComponent(runId)}`:null)
  const references=useMemo(()=>{
    const links:Link[]=[...(syntax.data?.edges??[])]
    if(run.data?.target_id===sid) {
      for(const check of run.data.report.checks) {
        for(const [i,edge] of (check.dispatch?.edges??[]).entries()) {
          links.push({id:`dispatch:${runId}:${check.test_id}:${i}`,type:'runtime dispatch',
            from:cid(edge.caller),to:cid(edge.callee),path:edge.path,line:edge.line,events:edge.events,run:runId,test:check.node})
        }
      }
    }
    return links
  },[syntax.data,run.data,sid,runId])
  const scanId=history.data?.scans.at(-1)?.id
  const scan=useRecord<{report:{findings:Finding[]}}>(scanId ? `/api/scans/${scanId}`:null)
  const report = useRecord<Impact>(reportId ? `/api/impact/${encodeURIComponent(reportId)}` : null)
  const [impactMode,setImpactMode] = useState(Boolean(reportId))
  const [base,setBase] = useState('')
  const [busy,setBusy] = useState(false)
  const [failure,setFailure] = useState('')
  const [selection,setSelection] = useState<{node?:Vertex;link?:Link}|null>(null)
  const graph = useMemo(()=>buildGraph(components.data??[],requirements.data??[],mappings.data??[],impactMode ? report.data : null,sid),[components.data,requirements.data,mappings.data,impactMode,report.data,sid])
  const node = selection ? selection.node : graph.nodes.find(n=>n.id===cid(Number(initialComponent)))
  const link = selection?.link
  const edge = link?.reviewed
  const records = [components,files,requirements,mappings,history,...(reportId ? [report] : [])]
  const errors = records.filter(r=>r.error)
  const loading = records.some(r=>r.loading)
  const wrongSide = report.data && ![report.data.base_id,report.data.target_id].includes(sid)
  const chooseReport = impactMode && !reportId
  const candidates = snapshots.filter(s=>s.repository_id===snapshot.repository_id && s.id!==sid)
  async function compare() {
    if (!base || busy) return
    setBusy(true); setFailure('')
    try {
      const result = await request<Impact>(`/api/snapshots/${base}/impact/${sid}`,{method:'POST'})
      window.location.assign(url(sid,result.id))
    } catch (err) { setFailure(err instanceof Error ? err.message : String(err)); setBusy(false) }
  }
  const tests = node?.requirement && report.data?.report.affected.find(r=>rid(r)===node.id)
  const testIds = tests && report.data ? (sid===report.data.target_id ? tests.target_test_candidates : tests.base_tests) :
    node?.requirement && !reportId ? mappedTests(graph.nodes,graph.edges,node.id).map(n=>n.component!.component_id) : []
  const observations = history.data?.evidence.filter(e=>node?.id===rid(e) || node?.id===cid(e.test_id)) ?? []
  return <div className="graph-page">
    <header className="page-head"><div><h1>Dependency graph</h1><p className="muted">Follow reviewed mappings from dependencies to their dependents.</p></div>
      <label>Snapshot <select value={sid} onChange={e=>window.location.assign(url(Number(e.target.value)))}>{snapshots.map(s=><option key={s.id} value={s.id}>#{s.id} · {s.git_commit.slice(0,8)}</option>)}</select></label></header>
    <div className="toolbar"><button aria-pressed={!impactMode} onClick={()=>reportId ? window.location.assign(url(sid)) : setImpactMode(false)}>Architecture</button>
      <button aria-pressed={impactMode} onClick={()=>setImpactMode(true)}>Impact</button></div>
    {errors.map((r,i)=><p key={i} role="alert">{r.error} <button onClick={r.retry}>Retry</button></p>)}
    {loading && <p role="status">Loading graph records…</p>}
    {wrongSide && <p role="alert">This impact report belongs to <a href={url(report.data!.target_id,report.data!.id)}>another snapshot</a>.</p>}
    {chooseReport && <section className="panel"><h2>Impact reports</h2>
      {history.data?.impact.map(r=><p key={r.id}><a href={url(sid,r.id)}>Report #{r.id} · Snapshot {r.base_id} → {r.target_id}</a></p>)}
      {history.data && !history.data.impact.length && <p>No impact reports for this snapshot.</p>}
      <label>Compare from <select value={base} onChange={e=>setBase(e.target.value)}><option value="">Choose base snapshot</option>{candidates.map(s=><option value={s.id} key={s.id}>#{s.id} · {s.git_commit.slice(0,8)}</option>)}</select></label>
      <button disabled={!base||busy} onClick={compare}>{busy?'Comparing…':'Create impact report'}</button>{failure && <p role="alert">{failure}</p>}</section>}
    {!chooseReport && !wrongSide && !loading && !errors.length && <>
      {report.data && <p>Impact #{report.data.id} · <a href={url(report.data.base_id,report.data.id)}>Base #{report.data.base_id}</a> → <a href={url(report.data.target_id,report.data.id)}>Target #{report.data.target_id}</a>. Showing {report.data.target_id===sid?'target':'base'} witnesses as recorded.
        {report.data.report.runtime_inputs_unknown && ' Runtime input changes are unknown.'}
        {!!report.data.report.changed_runtime_inputs.length && ` Changed runtime inputs: ${report.data.report.changed_runtime_inputs.join(', ')}.`}</p>}
      {report.data && <WitnessOverlay impact={report.data}/>}
      {report.data && <ArchitectureChanges id={report.data.id}/>}
      <div className="graph-layout">
      <div>{syntax.loading && <p role="status">Reading structural references…</p>}
      {!reportId && <div className="panel"><label htmlFor="dispatch-run">Runtime dispatch · verification run</label>
        <select id="dispatch-run" value={runId} onChange={e=>{setSelection(null);setRunId(e.target.value)}}>
          <option value="">Static references only</option>{history.data?.verification_runs.map(r=><option key={r.id} value={r.id}>{r.created_at} · {r.id}</option>)}
        </select>
        {!history.data?.verification_runs.length && <p>No verification run recorded on this snapshot.</p>}
        {run.loading && <p role="status">Loading observed calls…</p>}{run.error && <p role="alert">{run.error} <button onClick={run.retry}>Retry</button></p>}
        {run.data && (run.data.target_id!==sid ? <p role="alert">This run belongs to another snapshot.</p> :
          <><p>Observed Python calls during the selected tests, on the test thread. Unexecuted paths are unknown.</p>
          {run.data.report.checks.map(c=><p key={c.test_id}><code>{c.node}</code> · {c.dispatch
            ? `${c.dispatch.edges.length} resolved call sites${!c.dispatch.profiled || c.dispatch.limited?' · partial capture':''} · ${c.dispatch.unmatched} unmatched`
            : 'No dispatch capture'}</p>)}{!run.data.report.checks.length && <p>No checks selected.</p>}</>)}
      </div>}
      {syntax.error && <p role="alert">{syntax.error} <button onClick={syntax.retry}>Retry structural references</button></p>}
      {syntax.data && (syntax.data.limited || syntax.data.skipped.length>0) && <p>Partial structural coverage · {syntax.data.skipped.length} skipped files{syntax.data.limited && ' · relationship limit reached'}</p>}
      {scan.error && <p role="alert">{scan.error} <button onClick={scan.retry}>Retry scan</button></p>}
      <Explorer {...graph} key={runId} initialRelationship={runId && !reportId?'runtime dispatch':''} activeNode={node?.id} observations={history.data?.evidence} findings={scan.data?.report.findings} scanId={scanId} syntax={references} files={files.data??[]} repository={snapshot.path} initialComponent={initialComponent} impact={report.data} sid={sid} inspect={(node,link)=>setSelection({node,link})}/></div>
      <section className="panel graph-inspector" aria-label="Inspector"><h2>{node?.label ?? (edge ? `Mapping #${edge.mapping.id}` : link ? link.type : 'Inspector')}</h2>
      {!node && !link && <p className="muted">Select a node or mapping to inspect its record.</p>}
      {node && <><p>{readable(node.kind)} · {node.detail}{node.change && ` · ${node.change}`}</p>
        {node.path && <a href={`/inspect/${sid}/source?${new URLSearchParams({path:node.path,line:'1'})}`}>Open indexed file</a>}
        {node.component && <GraphSource sid={sid} component={node.component}/>}
        {node.observation && <a href={`/verification?sid=${sid}&evidence=${node.observation.id}`}>Inspect test result and artifact →</a>}
        {node.finding && <><p>{node.finding.message}</p><a href={`/inspect/${sid}/source?${new URLSearchParams({path:node.finding.path,line:String(node.finding.line)})}`}>Open cited line</a><a href={`/scans/${scanId}`}>Static scan #{scanId}</a></>}
        {node.requirement && <><p>{node.requirement.description}</p><a href={`/requirements?sid=${sid}&requirement=${node.requirement.invariant_id}`}>{node.requirement.key} · v{node.requirement.version}</a></>}
        {testIds.map(id=>{const test=graph.nodes.find(n=>n.id===cid(id)); return test && <p key={id}>Test candidate: <button onClick={()=>setSelection({node:test})}>{test.label}</button></p>})}
        {(node.requirement || node.kind==='test_candidate') && !observations.length &&
          <p className="empty">Missing evidence · No observation recorded for this selection on snapshot #{sid}.</p>}
        {observations.map(e=>{
          const test = components.data?.find(c=>c.component_id===e.test_id)
          return <div className="graph-observation" key={e.id}><small>Test observation · snapshot {sid}</small>
            <p>{test && <a href={source(sid,test)}>{test.qualified_name}</a>} · {e.outcome}</p>
            <a href={`/verification?sid=${sid}&evidence=${e.id}`}>Evidence #{e.id}</a></div>
        })}</>}
      {link?.path && <>{link.run ? <p>Observed dispatch · {link.events} call events during <code>{link.test}</code>. <a href={`/verification?sid=${sid}&run=${link.run}`}>Inspect run</a></p> :
        <p>{link.scope} {link.type} · static source reference. This relationship does not establish runtime dispatch or a security requirement.</p>}
        <a href={`/inspect/${sid}/source?${new URLSearchParams({path:link.path,line:String(link.line)})}`}>Source · {link.path}:{link.line}</a></>}
      {(link?.type==='calls'||link?.run) && graph.nodes.filter(n=>n.id===link.to && n.component).map(n=>
        <p key={n.id}>Callee: <a href={source(sid,n.component!)}>{n.component!.path} · {n.label}</a></p>)}
      {link?.type==='contains' && <p>Snapshot membership · {link.from==='root' ? snapshot.path : link.from.slice(5)} contains {link.to.startsWith('file:') ? link.to.slice(5) : graph.nodes.find(n=>n.id===link.to)?.label}.</p>}
      {edge && <><p>{graph.nodes.find(n=>n.id===edge.from)?.label} → {graph.nodes.find(n=>n.id===edge.to)?.label}</p><p>{edge.status} · review sequence {edge.sequence} · proposed by {edge.mapping.proposed_by}</p><p>Proposal: {edge.mapping.rationale}</p><ReviewCitation mapping={edge.mapping.id} sequence={edge.sequence}/></>}
      {link && ['produced','observed for','reported at'].includes(link.type) && <p>{link.from} → {link.to} · Recorded on snapshot #{sid}. Select an endpoint to inspect its provenance.</p>}
      </section>
      </div>
    </>}
  </div>
}

function GraphSource({sid,component}:{sid:number;component:Component}) {
  const path = new URLSearchParams({path:component.path,line:String(component.line_start)})
  const record = useRecord<{lines:string[];start_line:number}>(`/api/snapshots/${sid}/source?${path}`)
  return <>{record.loading && <p role="status">Loading source excerpt…</p>}
    {record.error && <p role="alert">{record.error} <button onClick={record.retry}>Retry source</button></p>}
    {record.data && <pre>{record.data.lines.map((line,i)=>`${record.data!.start_line+i}  ${line}`).join('\n')}</pre>}
    <a href={source(sid,component)}>Open source · lines {component.line_start}–{component.line_end}</a></>
}

function ReviewCitation({mapping,sequence}:{mapping:number;sequence:number}) {
  const record = useRecord<{reviews:{sequence:number;actor:string;rationale:string;reviewed_at:string}[]}>(`/api/mappings/${mapping}`)
  const decision = record.data?.reviews.find(r=>r.sequence===sequence)
  return <>{record.error && <p role="alert">{record.error} <button onClick={record.retry}>Retry decision</button></p>}
    {decision && <p>Decision by {decision.actor} · {decision.reviewed_at}<br/>{decision.rationale}</p>}
    <a href={`/api/mappings/${mapping}`}>Mapping and review history</a></>
}
