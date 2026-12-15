import {useMemo, useState} from 'react'
import {graph} from '../comparisons/selection'
import {pageSize, type Impact} from './model'

type Change = Impact['report']['changes'][number] & {qualified_name?:string; path?:string;base_path?:string;base_name?:string}
type Witness = Change['base'][number]['invariants'][number] & {key?:string}
type Path = {component:number; witness:Witness}
type Pair = {id:number; name:string; base:Path[]; target:Path[]}
const sides = ['base','target'] as const
const labels = {base:'Baseline', target:'Target'}
const statuses = ['Newly recorded','No longer recorded','Same requirement','No witnessed requirements'] as const

function compareChange(change:Change, index:number) {
  const pairs = new Map<number,Pair>()
  for (const side of sides) {
    for (const origin of change[side]) {
      for (const witness of origin.invariants as Witness[]) {
        let pair = pairs.get(witness.invariant_id)
        if (!pair) {
          pair = {id:witness.invariant_id, name:witness.key ?? `Requirement #${witness.invariant_id}`, base:[], target:[]}
          pairs.set(pair.id,pair)
        }
        pair[side].push({component:origin.component_id,witness})
      }
    }
  }
  const requirements = pairs.size ? [...pairs.values()] : [null]
  return requirements.map(pair => {
    const status = !pair ? statuses[3] : !pair.base.length ? statuses[0] : !pair.target.length ? statuses[1] : statuses[2]
    return {change, pair, status, key:`${index}:${pair?.id ?? 'empty'}`}
  })
}

function Paths({pair, change, side, impact}:{pair:Pair|null; change:Change; side:typeof sides[number]; impact:Impact}) {
  const sid = impact[`${side}_id`]
  const label = labels[side]
  const components = change[side]
  const paths = pair?.[side] ?? []
  const origins = paths.length ? [...new Set(paths.map(p => p.component))] : components.map(c => c.component_id)
  return <section><strong>{label} #{sid}</strong>
    {!paths.length && <p>{pair ? 'No witness recorded for this requirement.' : 'No witnessed requirements.'}</p>}
    {origins.map(component => <div key={component}>
      <a href={graph(sid,impact.id,component)}>Component #{component} in report graph</a>{' · '}
      <a href={`/inspect/${sid}/trace/${component}`}>Current {label.toLowerCase()} trace</a>
      {paths.filter(path => path.component === component).map(({witness},i) => <p key={i}>
        {witness.key ?? `Requirement #${witness.invariant_id}`} v{witness.version}:{' '}
        {witness.mapping_path.length ? <code>{witness.mapping_path.map(h => `${h.mapping_id}.${h.review_sequence}`).join(' → ')}</code> : 'No hops recorded'}
      </p>)}
    </div>)}
    {!components.length && <p>No matching component.</p>}
  </section>
}

export default function WitnessOverlay({impact}:{impact:Impact}) {
  const [filter,setFilter] = useState('')
  const [status,setStatus] = useState('')
  const [page,setPage] = useState(0)
  const rows = useMemo(() => impact.report.changes.flatMap(compareChange),[impact])
  const query = filter.trim().toLowerCase()
  const matches = useMemo(() => rows.filter(({change,pair,status:recorded}) => {
    if (status && status !== recorded) return false
    return !query || [change.qualified_name,change.path,change.base_path,change.base_name,change.change,pair?.name,pair?.id].join(' ').toLowerCase().includes(query)
  }),[rows,query,status])
  const pages = Math.max(1,Math.ceil(matches.length/pageSize))
  const current = Math.min(page,pages-1)
  return <details className="panel" style={{overflowWrap:'anywhere'}}>
    <summary><strong>Recorded witness changes</strong> · Baseline #{impact.base_id} → Target #{impact.target_id}</summary>
    <p className="muted">Compared by changed source and requirement. Each path lists its own mapping ID and review sequence in hop order.</p>
    <div className="graph-controls">
      <label>Find source or requirement<input type="search" value={filter} onChange={e => {setFilter(e.target.value); setPage(0)}}/></label>
      <label>Witness change<select value={status} onChange={e => {setStatus(e.target.value); setPage(0)}}>
        <option value="">All witness changes</option>{statuses.map(s => <option key={s}>{s}</option>)}
      </select></label>
    </div>
    {!rows.length && <p>No witnessed requirements in this comparison.</p>}
    {!!rows.length && !matches.length && <p>No matching records.</p>}
    {matches.slice(current*pageSize,(current+1)*pageSize).map(({key,change,pair,status}) => <details key={key}>
      <summary><strong>{change.qualified_name ?? change.path ?? 'Changed component'}</strong>{pair && ` · ${pair.name}`} · {status}</summary>
      <p>{change.path && <code>{change.path} · </code>}{change.change}</p>
      {change.base_path && <p>Baseline: <code>{change.base_path} · {change.base_name}</code></p>}
      <div style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(min(100%, 16rem),1fr))',gap:'1rem'}}>
        {sides.map(side => <Paths key={side} side={side} change={change} pair={pair} impact={impact}/>)}
      </div>
    </details>)}
    {pages > 1 && <div className="toolbar">
      <button disabled={!current} onClick={() => setPage(current-1)}>Previous</button>
      <span aria-live="polite">Page {current+1} of {pages} · {matches.length} records</span>
      <button disabled={current+1 >= pages} onClick={() => setPage(current+1)}>Next</button>
    </div>}
  </details>
}
