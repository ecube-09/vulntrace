import {useState} from 'react'
import {useRecord} from '../shared'
import type {SyntaxLink} from './model'

type Endpoint=[string,string,string]
type Relation={type:string;state:string;source:Endpoint;destination:Endpoint;base_count:number;target_count:number;base_site:SyntaxLink|null;target_site:SyntaxLink|null}
type Report={base_id:number;target_id:number;rows:Relation[];total:number;skipped:string[]}

function Site({sid,edge,count}:{sid:number;edge:SyntaxLink|null;count:number}){
  if (!edge) return <>No recorded reference</>
  const url=new URLSearchParams({path:edge.path,line:String(edge.line)})
  return <><a href={`/inspect/${sid}/source?${url}`}>L{edge.line} · snapshot {sid}</a><small> {count} occurrence{count===1?'':'s'}</small></>
}

export default function ArchitectureChanges({id}:{id:number}){
  const [open,setOpen]=useState(false),[page,setPage]=useState(1)
  const [status,setStatus]=useState('added'),[kind,setKind]=useState(''),[filter,setFilter]=useState('')
  const params=new URLSearchParams({change:status,relation:kind,q:filter,page:String(page)})
  const result=useRecord<Report>(open?`/api/impact/${id}/structure?${params}`:null)
  const data=result.data
  return <details className="panel" onToggle={e=>setOpen(e.currentTarget.open)}><summary><strong>Structural relationship changes</strong></summary>
    <p>Compare static references using the file and symbol matches recorded in this comparison. Each citation opens the original snapshot. These references do not establish security impact.</p>
    <form className="toolbar" onSubmit={e=>{e.preventDefault();setFilter(String(new FormData(e.currentTarget).get('q')??''));setPage(1)}}>
      <label>Reference state <select value={status} onChange={e=>{setStatus(e.target.value);setPage(1)}}><option value="">All states</option>{['added','removed','count changed','retained','uncertain'].map(v=><option key={v}>{v}</option>)}</select></label>
      <label>Relationship <select value={kind} onChange={e=>{setKind(e.target.value);setPage(1)}}><option value="">All types</option>{['declares','calls','cross-module calls','imports'].map(v=><option key={v}>{v}</option>)}</select></label>
      <label>Path or symbol<input name="q" maxLength={160}/></label><button>Filter references</button>
    </form>
    {result.loading && <p role="status">Comparing snapshot references…</p>}{result.error && <p role="alert">{result.error} <button onClick={result.retry}>Retry</button></p>}
    {data && <>{data.skipped.length>0 && <p>Partial coverage: {data.skipped.length} paths unavailable or unparsed.</p>}
      {!data.total?<p>No matching references.</p>:<div className="table-scroll"><table><thead><tr><th>Reference</th><th>State</th><th>Baseline</th><th>Target</th></tr></thead><tbody>
        {data.rows.map(r=><tr key={JSON.stringify([r.type,r.source,r.destination])}><td><code>{r.source[2]||r.source[0]}</code> {r.type} <code>{r.destination[2]||r.destination[0]}</code></td><td>{r.state}</td><td><Site sid={data.base_id} edge={r.base_site} count={r.base_count}/></td><td><Site sid={data.target_id} edge={r.target_site} count={r.target_count}/></td></tr>)}
      </tbody></table></div>}
      {data.total>40 && <div className="toolbar"><button disabled={page===1} onClick={()=>setPage(page-1)}>Previous</button>Page {page} of {Math.ceil(data.total/40)}<button disabled={page*40>=data.total} onClick={()=>setPage(page+1)}>Next</button></div>}</>}
  </details>
}
