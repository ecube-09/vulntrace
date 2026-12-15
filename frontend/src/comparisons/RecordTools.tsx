import {useState, type FormEvent} from 'react'
import {request,useRecord} from '../shared'

type Diff = {lines:string[];limited:boolean;origins:{sid:number;path:string;present:boolean;sha256:string|null}[]}
export function FileDiff({id,files,file,select,moves=[]}:{id:number;files:string[];file:string;select:(path:string)=>void;moves?:{base:string;target:string;basis:string}[]}) {
  const move=moves.find(m=>m.base===file||m.target===file)
  const paired=new Set(moves.map(m=>m.base))
  const result=useRecord<Diff>(file?`/api/impact/${id}/diff?${new URLSearchParams({path:file})}`:null)
  return <section className="panel"><h2>Source changes</h2>
    <label htmlFor="diff-file">Changed file</label>
    <select id="diff-file" value={move?.target??file} onChange={e=>select(e.target.value)}><option value="">Choose an indexed file</option>{files.filter(f=>!paired.has(f)).map(f=><option key={f}>{f}</option>)}</select>
    {move && <p><code>{move.base} → {move.target}</code> · {move.basis}</p>}
    {result.loading && <p role="status">Comparing stored source…</p>}
    {result.error && <p role="alert">{result.error} <button onClick={result.retry}>Retry</button></p>}
    {result.data && <><div className="toolbar">{result.data.origins.map((side,i)=><span key={i}>{i?'Target':'Baseline'} #{side.sid} · {side.present?<a href={`/repositories?sid=${side.sid}&file=${encodeURIComponent(side.path??file)}`}>Inspect file</a>:'Absent'}</span>)}</div>
      <pre className="source-diff" tabIndex={0}>{result.data.lines.map((line,i)=><span key={i} className={line.startsWith('+')?'added':line.startsWith('-')?'removed':''}>{line}{'\n'}</span>)}</pre>
      {!result.data.lines.length && <p>No decoded line differences; compare file provenance.</p>}
      {result.data.limited && <p>First 600 diff lines shown.</p>}</>}
  </section>
}

type Note={id:number;actor:string;body:string;created_at:string}
export function InvestigationNotes({id}:{id:number}) {
  const url=`/api/impact/${id}/notes`
  const result=useRecord<Note[]>(url)
  const [key,setKey]=useState(()=>crypto.randomUUID())
  const [busy,setBusy]=useState(false), [message,setMessage]=useState('')
  async function save(e:FormEvent<HTMLFormElement>){
    e.preventDefault()
    const form=e.currentTarget
    setBusy(true); setMessage('')
    try{
      const body={...Object.fromEntries(new FormData(form)),request_id:key}
      await request(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
      form.reset();setKey(crypto.randomUUID());result.retry();setMessage('Note saved.')
    } catch(err){setMessage(String(err))}
    finally{setBusy(false)}
  }
  return <section className="panel" id="notes"><h2>Investigation notes</h2><p>Reviewer observations about this comparison. Notes do not change verification status.</p>
    <form className="note-form" onSubmit={save} onChange={()=>setKey(crypto.randomUUID())}>
      <label>Reviewer<input required name="actor" maxLength={160} disabled={busy}/></label><label>Note<textarea required name="body" maxLength={4000} disabled={busy}/></label>
      <button disabled={busy}>Save note</button><output aria-live="polite">{message}</output></form>
    {result.loading && <p>Loading notes…</p>}{result.error && <p role="alert">{result.error} <button onClick={result.retry}>Retry</button></p>}
    {result.data?.map(n=><article key={n.id}><strong>{n.actor}</strong> · <time>{n.created_at}</time><p style={{whiteSpace:'pre-wrap'}}>{n.body}</p></article>)}
  </section>
}
