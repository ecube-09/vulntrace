import {useMemo, useRef, useState} from 'react'
import {architecture, cid, pageRows, traceGraph, witnessEdges, type Edge, type Impact, type Link, type Row, type Vertex} from './model'
import {attachRecords,type Observation,type Finding} from './model'

const readable = (value:string) => value.replaceAll('_',' ')
const typeCode = (kind:string) => ({repository:'R',file:'F',requirement:'Q',test_candidate:'T',evidence:'E','static finding':'S'}[kind] ?? 'C')
type Props = {nodes:Vertex[]; edges:Edge[]; activeNode?:string; initialRelationship?:string;observations?:Observation[]; findings?:Finding[];scanId?:number;syntax?:Link[]; files:{path:string}[]; repository:string; initialComponent:string|null; impact:Impact|null; sid:number; inspect:(node?:Vertex,link?:Link)=>void}

export default function Explorer({nodes,edges,activeNode,initialRelationship='',observations,findings,scanId,syntax,files,repository,initialComponent,impact,sid,inspect}:Props) {
  const model = useMemo(()=>{
    const changed=new Set(impact?.report.changed_files??[])
    const data=architecture(nodes,edges,impact?files.filter(f=>changed.has(f.path)):files,repository)
    if (!impact && syntax) {
      for (const link of syntax) {
        if (data.vertices.has(link.from) && data.vertices.has(link.to)) data.links.push(link)
      }
    }
    attachRecords(data,observations??[],findings??[],scanId)
    return data
  },[nodes,edges,syntax,files,repository,impact,observations,findings,scanId])
  const [relationship,setRelationship] = useState(initialRelationship)
  const relationshipTypes = new Set<string>(model.links.map(l=>l.type))
  if (model.links.some(l=>l.scope==='cross-module')) relationshipTypes.add('cross-module calls')
  if (initialRelationship) relationshipTypes.add(initialRelationship)
  const [focus,setFocus] = useState(initialComponent ? cid(Number(initialComponent)) : 'root')
  const [tracing,setTracing] = useState(false)
  const [depth,setDepth] = useState(Infinity)
  const [page,setPage] = useState(0)
  const [text,setText] = useState('')
  const [kind,setKind] = useState('')
  const [status,setStatus] = useState('')
  const [change,setChange] = useState('')
  const [structured,setStructured] = useState(() => window.matchMedia('(max-width: 650px)').matches)
  const [labels,setLabels] = useState(true)
  const [zoom,setZoom] = useState(1)
  const [selection,setSelection] = useState('')
  const viewport = useRef<HTMLDivElement>(null)
  const anchor = model.vertices.get(focus)
  const search = text.trim().toLowerCase()
  const searching = !tracing && Boolean(search||kind||change||status||relationship)
  const incident = (link:Link):Row => ({link,node:model.vertices.get(link.from===focus?link.to:link.from)!})
  const rows:Row[] = []
  if (tracing) {
    const reached = impact ? witnessEdges(impact,sid,focus,edges,depth) : traceGraph(edges,focus,depth).edges
    for (const e of reached) rows.push({node:model.vertices.get(e.to)!,link:{from:e.from,to:e.to,id:`e${e.mapping.id}`,type:'mapping',reviewed:e}})
  } else if (status || relationship) {
    for (const link of model.links) if ((!status||link.reviewed?.status===status) && (!relationship||link.type===relationship||`${link.scope} ${link.type}`===relationship)) rows.push({link,node:model.vertices.get(link.to)!})
  } else if (searching || (focus==='root' && impact)) {
    for (const n of model.vertices.values()) if (n.id!=='root') rows.push({node:n})
  } else {
    for (const link of model.links) {
      if (link.from===focus || (link.type!=='contains' && link.to===focus)) rows.push(incident(link))
    }
  }
  const matches = rows.filter(({node,link})=>{
    const ends = link ? [model.vertices.get(link.from)!,model.vertices.get(link.to)!] : [node]
    return ends.some(n=>(!kind||kind===n.kind) && (!change||change===(n.change??'context')) && (!search||`${n.label} ${n.detail}`.toLowerCase().includes(search)))
  })
  const result = pageRows(matches,page)
  const sharedSource = result.rows[0]?.link?.from
  const branch = sharedSource && result.rows.every(r=>r.link?.type==='contains' && r.link.from===sharedSource) ? model.vertices.get(sharedSource) : undefined
  function clearFilters() {setKind('');setStatus('');setText('');setChange('');setRelationship('');setPage(0)}
  function selectNode(n:Vertex) {inspect(n);setSelection(n.id)}
  function navigate(n:Vertex) {
    clearFilters();setFocus(n.id);setTracing(false);selectNode(n)
  }
  function selectLink(link:Link) {inspect(undefined,link);setSelection(link.id)}
  function nodeButton(n:Vertex) {
    return <button className="graph-card" aria-pressed={selection===n.id} title={`${readable(n.kind)}: ${n.label}`} aria-label={`Inspect ${readable(n.kind)} ${n.label}`} onClick={()=>selectNode(n)}>
      <small>{typeCode(n.kind)} · {readable(n.kind)}{n.change && ` · ${n.change}`}</small>
      {labels && <strong>{n.label}</strong>}
    </button>
  }
  function linkButton(link:Link) {
    const label = link.reviewed ? `${link.reviewed.status} #${link.reviewed.mapping.id}` : link.type
    return <button className={`graph-connection ${link.type}`} aria-pressed={selection===link.id} aria-label={`Inspect ${label}: ${model.vertices.get(link.from)?.label} to ${model.vertices.get(link.to)?.label}`} onClick={()=>selectLink(link)}><span>{labels || structured ? label : '→'}</span></button>
  }
  const selectedNode = model.vertices.get(activeNode??selection) ?? anchor
  function fit() {
    const available = viewport.current?.clientWidth
    setZoom(available ? Math.min(1.5,available/680) : 1)
    viewport.current?.scrollTo({top:0,left:0})
  }
  return <section className="panel graph-explorer" aria-label="Graph explorer">
    <div className="graph-legend" aria-label="Graph legend"><strong>Legend</strong> R Repository · F File · C Component · T Test · Q Requirement · E Evidence · S Static finding
      <span><i className="membership-key"/> contains</span><span><i className="mapping-key"/> directed mapping (review status shown)</span></div>
    {scanId && <p className="muted">Static findings: <a href={`/scans/${scanId}`}>snapshot scan #{scanId}</a>. Test observations are shown at their origin revision.</p>}
    <div className="toolbar graph-controls">
      <label>Relationship<select value={relationship} disabled={tracing} onChange={e=>{setRelationship(e.target.value);setPage(0)}}><option value="">All relationships</option>{[...relationshipTypes].sort().map(t=><option key={t}>{t}</option>)}</select></label>
      <label>Find node<input type="search" value={text} placeholder="Name or path" onChange={e=>{setText(e.target.value);setPage(0)}}/></label>
      <label>Node type<select value={kind} onChange={e=>{setKind(e.target.value);setPage(0)}}><option value="">All types</option>{[...new Set([...model.vertices.values()].map(n=>n.kind))].filter(k=>k!=='repository').sort().map(k=><option key={k} value={k}>{readable(k)}</option>)}</select></label>
      <label>Mapping status<select disabled={tracing} value={tracing?'confirmed':status} onChange={e=>{setStatus(e.target.value);setPage(0)}}><option value="">All statuses</option>{['confirmed','pending','rejected'].map(s=><option key={s}>{s}</option>)}</select></label>
      {impact && <label>Change state<select value={change} onChange={e=>{setChange(e.target.value);setPage(0)}}><option value="">All changes</option>{['added','modified','moved','renamed','deleted','ambiguous','context'].map(s=><option key={s}>{s}</option>)}</select></label>}
    </div>
    <div className="toolbar"><button onClick={()=>navigate(model.root)}>{impact?'Report overview':'Repository root'}</button>
      {selectedNode && selectedNode.id!=='root' && <button onClick={()=>navigate(selectedNode)}>Explore {selectedNode.label}</button>}
      <button disabled={!selectedNode?.component} onClick={()=>{if (selectedNode) {navigate(selectedNode);setTracing(true)}}}>Trace security impact</button>
      <label>Trace depth <select value={String(depth)} onChange={e=>{setDepth(Number(e.target.value));setPage(0)}}>{[0,1,2,3,5,Infinity].map(d=><option key={d} value={String(d)}>{d===Infinity?'Full reachable':d}</option>)}</select></label>
      {tracing && <button onClick={()=>{clearFilters();setTracing(false)}}>End trace</button>}
    </div>
    <h2>{tracing ? 'Potential impact through confirmed mappings' : searching ? 'Search results' : impact && focus==='root' ? 'Impact records' : anchor?.label ?? 'Unknown component'}</h2>
    <p className="muted">{tracing ? `From ${anchor?.label ?? focus} · ${impact?'recorded witness paths':'confirmed mappings only'}` : 'Select a node to inspect it, then explore its contents or mappings.'}</p>
    <div className="toolbar"><button aria-pressed={structured} onClick={()=>setStructured(!structured)}>{structured?'Show diagram':'Structured view'}</button>
      {!structured && <><button aria-pressed={labels} onClick={()=>setLabels(!labels)}>Labels</button><button aria-label="Zoom out" disabled={zoom<=0.5} onClick={()=>setZoom(Math.max(.5,zoom-.25))}>−</button><span>{Math.round(zoom*100)}%</span><button aria-label="Zoom in" disabled={zoom>=2} onClick={()=>setZoom(Math.min(2,zoom+.25))}>+</button><button onClick={fit}>Fit</button></>}
      <button disabled={result.current===0} onClick={()=>setPage(result.current-1)}>Previous</button><span aria-live="polite">Page {result.current+1} of {result.count} · {matches.length} records</span><button disabled={result.current+1===result.count} onClick={()=>setPage(result.current+1)}>Next</button>
    </div>
    {!result.rows.length && <p className="empty">{tracing?'No confirmed mappings at this depth match the filters.':'No records in this view.'}</p>}
    {structured ? <ol className="graph-records">{result.rows.map(({node,link})=><li key={link?.id??node.id}>
      {link ? <><button onClick={()=>selectNode(model.vertices.get(link.from)!)}>{model.vertices.get(link.from)?.label}</button> {linkButton(link)} → <button onClick={()=>selectNode(model.vertices.get(link.to)!)}>{model.vertices.get(link.to)?.label}</button></> :
      <button onClick={()=>selectNode(node)}>{node.label}</button>} · {readable(node.kind)}</li>)}</ol>
    : <div className="graph-viewport" ref={viewport}><div className={`graph-lanes ${branch?'graph-tree':''}`} style={{width:680*zoom,fontSize:`${zoom}rem`}}>
      {branch && <div className="graph-parent" style={{gridRow:`1 / span ${result.rows.length}`}}>{nodeButton(branch)}</div>}
      {result.rows.map(({node,link})=><div className="graph-lane" key={link?.id??node.id}>{link ? <>{!branch && nodeButton(model.vertices.get(link.from)!)}{linkButton(link)}{nodeButton(model.vertices.get(link.to)!)}</> : nodeButton(node)}</div>)}
    </div></div>}
  </section>
}
