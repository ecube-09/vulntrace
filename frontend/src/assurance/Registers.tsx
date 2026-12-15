import { useState, type FormEvent, type ReactNode } from 'react'
import { type Snapshot, request, useRecord } from '../shared'
import './registers.css'
import VerifyAction from './VerifyAction'

type Props = { snapshots: Snapshot[] }
type Definition = { invariant_id: number; version: number; key: string; title: string; description: string; category: string }
type Mapping = { id: number; dependency_id: number; invariant_id: number | null; version: number; status: string; sequence: number; proposed_by: string; rationale: string }
type Observation = { id: number; invariant_id: number; version: number; test_id: number; outcome: string; run_id: string; executed_at: string }
type Component = { component_id: number; qualified_name: string; path: string; kind: string; line_start: number }
type Origin = Observation & { snapshot_id: number; git_commit: string; actor: string; environment_digest: string; report_xml: string; report_digest: string; exit_code: number; dependencies: { test_key: string[] } }
type History = { evidence: Observation[]; verification_runs: { id: string; created_at: string }[] }
type Check = { test_id: number; node: string; executed_at?: string; outcome: string; detail?: string; evidence_ids: number[] }
type Run = { report: { checks: Check[]; blocked: { reason: string; invariant_id?: number; test_id?: number }[]; preparation_error?: string; image: string } }

function query(name: string) { return new URLSearchParams(window.location.search).get(name) }
function link(page: string, sid: number, params: Record<string,string> = {}) {
  return `/${page}?${new URLSearchParams({ sid: String(sid), ...params })}`
}
function Register({ snapshots, page, children }: Props & { page: string; children: (snapshot: Snapshot) => ReactNode }) {
  const sid = query('sid')
  const current = sid === null ? snapshots[0] : snapshots.find(s => String(s.id) === sid)
  return <div className="assurance-register"><header className="page-head"><h1>{page === 'verification' ? 'Verification' : 'Requirements'}</h1>
    <label>Snapshot <select value={current?.id ?? ''} onChange={e => location.assign(link(page, Number(e.target.value)))}>
      {!current && <option value="">Select snapshot</option>}
      {snapshots.map(s => <option key={s.id} value={s.id}>#{s.id} · {s.path} · {s.git_commit.slice(0, 12)}</option>)}
    </select></label></header>
    {current ? children(current) : <p className="empty">{snapshots.length ? 'Snapshot unavailable.' : 'No snapshots recorded.'}</p>}</div>
}
function State({ loading, error, retry }: { loading: boolean; error: string; retry: () => void }) {
  if (error) return <p role="alert">{error} <button onClick={retry}>Retry</button></p>
  return loading ? <p role="status">Loading records…</p> : null
}

function Table({ columns, children }: { columns: string[]; children: ReactNode }) {
  return <div className="table-scroll"><table><thead><tr>{columns.map(h => <th scope="col" key={h}>{h}</th>)}</tr></thead><tbody>{children}</tbody></table></div>
}
function outcome(value: string) {
  return value === 'infrastructure_error' ? 'Runner error' : value.charAt(0).toUpperCase() + value.slice(1)
}
function Review({ mapping: m, refresh, sid, component }: { mapping: Mapping; refresh: () => void; sid: number; component?: Component }) {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [open, setOpen] = useState(false)
  const history = useRecord<{reviews: {sequence:number; actor:string; rationale:string; reviewed_at:string; status:string}[]}>(open ? `/api/mappings/${m.id}` : null)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    setBusy(true)
    setMessage('')
    try {
      await request(`/api/mappings/${m.id}/reviews`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ expected_sequence: m.sequence, actor: data.get('actor'), rationale: data.get('rationale'), status: data.get('status') }) })
      setMessage('Review saved.')
      refresh()
    } catch (err) { setMessage(String(err)) }
    finally { setBusy(false) }
  }
  return <details onToggle={e => setOpen(e.currentTarget.open)}><summary>{component?.qualified_name ?? `Component #${m.dependency_id}`} · {m.status}</summary>
    <p><a href={`/inspect/${sid}/trace/${m.dependency_id}`}>{component ? `${component.path}:${component.line_start}` : 'Dependency trace'}</a></p>
    <p>Mapping #{m.id} proposed by {m.proposed_by}: {m.rationale}</p>
    <State {...history}/>{history.data?.reviews.map(r => <p key={r.sequence}>#{r.sequence} · {r.status} by {r.actor} · {r.reviewed_at}<br/>{r.rationale}</p>)}
    {history.data?.reviews.length === 0 && <p>No review decisions yet.</p>}
    <form className="toolbar" onSubmit={submit}>
      <label>Reviewer <input required name="actor"/></label>
      <label>Rationale <textarea required name="rationale"/></label>
      <label>Decision <select name="status">{['confirmed','rejected'].filter(s => s !== m.status).map(s => <option key={s}>{s}</option>)}</select></label>
      <button className="primary" disabled={busy}>Save review</button>
    </form><p role="status">{message}</p></details>
}

function RequirementList({ snapshot: s }: { snapshot: Snapshot }) {
  const definitions = useRecord<Definition[]>(`/api/repositories/${s.repository_id}/invariants`)
  const mappings = useRecord<Mapping[]>(`/api/snapshots/${s.id}/mappings`)
  const components = useRecord<Component[]>(`/api/snapshots/${s.id}/components`)
  const history = useRecord<History>(`/api/snapshots/${s.id}/history`)
  const byId = new Map(components.data?.map(c => [c.component_id,c]))
  const [search, setSearch] = useState('')
  const selected = query('requirement')
  const records = definitions.data?.filter(d => (!selected || String(d.invariant_id) === selected || d.key === selected)
    && `${d.key} ${d.title} ${d.description} ${d.category}`.toLowerCase().includes(search.trim().toLowerCase()))
  return <><div className="toolbar"><a href={`/inspect/${s.id}#graph`}>Manage definitions and mappings</a>
    {selected && <a href={link('requirements', s.id)}>All requirements</a>}</div>
    <section className="panel"><h2>Requirement revisions</h2>
    <label>Filter requirements <input type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder="Key, title or category"/></label>
    <State {...definitions}/><State {...mappings}/><State {...components}/><State {...history}/>
    {records?.length === 0 && <p className="empty">No matching requirement definitions.</p>}
    {!!records?.length && <Table columns={['Requirement','Direct mappings','Evidence at this snapshot']}>{records.map(d => {
      const edges = mappings.data?.filter(m => m.invariant_id === d.invariant_id && m.version === d.version)
      const observations = history.data?.evidence.filter(e => e.invariant_id === d.invariant_id && e.version === d.version)
      return <tr key={`${d.invariant_id}:${d.version}`}><td>
        <a href={link('requirements', s.id, { requirement: String(d.invariant_id) })}>{d.key}</a> · v{d.version} · {d.category}
        <strong>{d.title}</strong><p>{d.description}</p></td><td>
        {edges?.map(m => <Review key={`${m.id}:${m.sequence}`} mapping={m} component={byId.get(m.dependency_id)} sid={s.id} refresh={mappings.retry}/>)}
        {edges?.length === 0 && <p className="muted">No direct mappings for this revision.</p>}
        </td><td>{observations?.map(e => <p key={e.id}><a href={link('verification',s.id,{evidence:String(e.id)})}>{byId.get(e.test_id)?.qualified_name ?? `Test #${e.test_id}`}</a> · {outcome(e.outcome)}</p>)}
        {observations?.length === 0 && 'None recorded'}</td></tr>
    })}</Table>}</section></>
}
export function Requirements(props: Props) {
  return <Register {...props} page="requirements">{s => <RequirementList snapshot={s} key={s.id}/>}</Register>
}

function RunDetail({ id, sid }: { id: string; sid: number }) {
  const record = useRecord<Run>(`/api/verification-runs/${encodeURIComponent(id)}`)
  const report = record.data?.report
  return <><State {...record}/>{report && <><p>Runner image: {report.image}</p>
    <a href={`/graph?sid=${sid}&run=${id}`}>Inspect runtime dispatch in graph</a>
    {report.preparation_error && <p>Preparation error: {report.preparation_error}</p>}
    {report.checks.length === 0 && <p>No checks selected.</p>}
    {!!report.checks.length && <Table columns={['Test','Executed','Outcome','Evidence']}>{report.checks.map(c => <tr key={c.test_id}><td>{c.node}</td><td>{c.executed_at ?? 'Not executed'}</td>
      <td>{outcome(c.outcome)}{c.detail && <p>{c.detail}</p>}</td><td>
      {c.evidence_ids.length === 0 && 'None recorded'}
      {c.evidence_ids.map(eid => <p key={eid}><a href={link('verification', sid, { evidence: String(eid), run:id })}>Evidence #{eid}</a></p>)}</td></tr>)}</Table>}
    {report.blocked.map((b,i) => <p key={i}>Blocked{b.invariant_id && ` · Requirement #${b.invariant_id}`}: {b.reason}</p>)}</>}</>
}
function RunRow({ id, date, sid }: { id: string; date: string; sid: number }) {
  const [open, setOpen] = useState(query('run') === id)
  return <details open={open} onToggle={e => setOpen(e.currentTarget.open)}><summary>{date} · {id}</summary>{open && <RunDetail id={id} sid={sid}/>}</details>
}
function Artifact({ evidence: e }: { evidence: Origin }) {
  const components = useRecord<Component[]>(`/api/snapshots/${e.snapshot_id}/components`)
  const test = components.data?.find(c => c.component_id === e.test_id)
  const xml = new DOMParser().parseFromString(e.report_xml,'application/xml')
  const failure = xml.querySelector('testcase > failure, testcase > error')
  return <><State {...components}/>{test && <p><a href={`/inspect/${e.snapshot_id}/source?${new URLSearchParams({path:test.path,line:String(test.line_start)})}`}>Origin source · {test.path}:{test.line_start}</a></p>}
    <a download={`evidence-${e.id}.xml`} href={`data:application/xml;charset=utf-8,${encodeURIComponent(e.report_xml)}`}>Download JUnit XML</a>
    {failure && <><h3>JUnit diagnostic</h3><pre>{[failure.getAttribute('message'),failure.textContent].filter(Boolean).join('\n')}</pre></>}</>
}
function EvidenceDetail({ id, sid }: { id: number; sid: number }) {
  const record = useRecord<Origin>(`/api/evidence/${id}`)
  const e = record.data
  if (e && e.snapshot_id !== sid) return <section className="panel"><h2>Different origin snapshot</h2>
    <p>Observation #{id} was collected on snapshot #{e.snapshot_id}. <a href={link('verification',e.snapshot_id,{evidence:String(id)})}>Inspect evidence at its origin</a>.</p></section>
  return <section className="panel"><h2>Evidence #{id}</h2><State {...record}/>{e && <>
    <p><strong>{e.outcome}</strong> · Exit code {e.exit_code} · {e.executed_at}</p>
    <dl>{Object.entries({ 'Origin snapshot': e.snapshot_id, Commit: e.git_commit, Test: e.dependencies.test_key.join(' · '),
      Actor: e.actor, Run: e.run_id, 'Environment digest': e.environment_digest, 'Report digest': e.report_digest }).map(([k,v]) =>
      <div key={k}><dt>{k}</dt><dd style={{overflowWrap:'anywhere'}}>{v}</dd></div>)}</dl>
    <a href={link('requirements', e.snapshot_id, { requirement: String(e.invariant_id) })}>Requirement #{e.invariant_id} · v{e.version}</a>
    <Artifact evidence={e}/>
  </>}</section>
}
function VerificationList({ sid }: { sid: number }) {
  const history = useRecord<History>(`/api/snapshots/${sid}/history`)
  const components = useRecord<Component[]>(`/api/snapshots/${sid}/components`)
  const byId = new Map(components.data?.map(c => [c.component_id,c]))
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const selected = query('evidence')
  const run = query('run')
  const requirement = query('requirement')
  const rows = history.data?.evidence.filter(e => (!requirement || String(e.invariant_id) === requirement)
    && (!status || e.outcome === status)
    && `${e.id} ${e.run_id} ${byId.get(e.test_id)?.qualified_name ?? ''} ${e.test_id}`.toLowerCase().includes(search.trim().toLowerCase()))
  return <><div className="toolbar"><a href={`/inspect/${sid}#evidence`}>Assess this snapshot</a>
    {(selected || requirement || run) && <a href={link('verification', sid)}>All verification records</a>}</div>
    {selected && (/^[1-9]\d*$/.test(selected) && Number.isSafeInteger(Number(selected)) ? <EvidenceDetail id={Number(selected)} sid={sid}/> : <p role="alert">Invalid evidence ID.</p>)}
    <VerifyAction sid={sid} onComplete={history.retry}/>
    <section className="panel"><h2>Snapshot evidence{requirement && ` for requirement #${requirement}`}</h2>
      <div className="toolbar"><label>Find evidence <input type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder="Test, run or evidence ID"/></label>
        <label>Outcome <select value={status} onChange={e => setStatus(e.target.value)}><option value="">All outcomes</option>
          {['passed','failed','inconclusive'].map(v => <option key={v} value={v}>{outcome(v)}</option>)}</select></label></div>
      <State {...history}/><State {...components}/>
      {rows?.length === 0 && <p className="empty">{search || status || requirement ? 'No matching evidence.' : 'No recorded evidence.'}</p>}
      {!!rows?.length && <div className="table-scroll"><table><thead><tr>{['Evidence','Requirement','Test','Outcome','Executed'].map(h => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>{rows.map(e => <tr key={e.id}><td><a href={link('verification', sid, { evidence: String(e.id) })}>#{e.id}</a></td>
          <td><a href={link('requirements', sid, {requirement:String(e.invariant_id)})}>#{e.invariant_id} · v{e.version}</a></td><td>{byId.get(e.test_id)?.qualified_name ?? `#${e.test_id}`}</td><td>{outcome(e.outcome)}</td><td>{e.executed_at}</td></tr>)}</tbody></table></div>}
    </section><section className="panel"><h2>Snapshot verification runs</h2>
      <State {...history}/>
      {run && history.data && !history.data.verification_runs.some(r => r.id === run) && <p role="alert">Run not found at this snapshot.</p>}
      {history.data?.verification_runs.map(r => <RunRow key={r.id} id={r.id} date={r.created_at} sid={sid}/>)}
      {history.data?.verification_runs.length === 0 && <p className="empty">No verification runs recorded.</p>}
    </section></>
}
export function Verification(props: Props) {
  return <Register {...props} page="verification">{s => <VerificationList sid={s.id} key={s.id}/>}</Register>
}
