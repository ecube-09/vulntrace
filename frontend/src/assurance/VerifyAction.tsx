import {useState} from 'react'
import {request,useRecord} from '../shared'

export default function VerifyAction({sid,impactId,base,onComplete}:{sid:number;impactId?:number;base?:number;onComplete?:()=>void}) {
  const config=useRecord<{enabled:boolean}>('/api/workspace/runner')
  const [busy,setBusy]=useState(false),[error,setError]=useState('')
  const [key,setKey]=useState(()=>crypto.randomUUID())
  const [run,setRun]=useState('')
  async function start(){
    setBusy(true);setError('')
    try {
      const record=await request<{id:string}>(`/api/snapshots/${sid}/verify`,{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({request_id:key,impact_id:impactId??null})})
      setRun(record.id)
      onComplete?.()
    } catch(e){setError(String(e))}
    finally{setBusy(false)}
  }
  return <details className="panel"><summary>Run verification on snapshot #{sid}</summary>
    <p>{impactId ? `Run the reviewed checks selected for comparison #${impactId}.` : 'Run all reviewed baseline checks for this snapshot.'} Each selected test executes in the offline Docker runner.</p>
    {config.loading && <p role="status">Checking runner configuration…</p>}
    {config.error && <p role="alert">{config.error} <button onClick={config.retry}>Retry</button></p>}
    {config.data && !config.data.enabled && <><p>Browser execution is disabled. Run locally:</p><pre>uv run vulntrace verify {sid}{base?` --base ${base}`:''}</pre></>}
    {config.data?.enabled && !run && <button disabled={busy} onClick={start}>{busy?'Waiting for runner…':'Confirm and run reviewed checks'}</button>}
    {error && <p role="alert">{error} <a href={`/verification?sid=${sid}`}>Inspect run history</a> · <button onClick={()=>{setKey(crypto.randomUUID());setError('')}}>Prepare new request</button></p>}
    {run && <p><a href={`/verification?sid=${sid}&run=${run}`}>Inspect recorded run →</a> <button onClick={()=>{setRun('');setKey(crypto.randomUUID())}}>Prepare another batch</button></p>}
  </details>
}
