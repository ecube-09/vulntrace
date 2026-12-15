import {useState} from 'react'
import {useRecord} from '../shared'

export default function CommitDetails({sid,label='Commit metadata'}:{sid:number;label?:string}) {
  const [open,setOpen]=useState(false)
  const result=useRecord<{subject:string;parents:string[]}>(open?`/api/snapshots/${sid}/commit`:null)
  return <details onToggle={e=>setOpen(e.currentTarget.open)}><summary>{label}</summary>
    {result.loading && <p>Reading pinned commit…</p>}
    {result.error && <p role="alert">{result.error} <button onClick={result.retry}>Retry</button></p>}
    {result.data && <><p>{result.data.subject||'No commit subject'}</p><p>Parents: {result.data.parents.join(', ')||'Root commit'}</p></>}
  </details>
}
