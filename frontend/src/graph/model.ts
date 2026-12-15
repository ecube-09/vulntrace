export type Component = {component_id:number; kind:string; qualified_name:string; path:string; line_start:number; line_end:number}
export type Revision = {invariant_id:number; version:number}
export type Requirement = Revision & {key:string; title:string; description:string; category:string}
export type Mapping = {id:number; dependency_id:number; dependent_id:number|null; invariant_id:number|null; version:number|null; status:string; sequence:number; rationale:string; proposed_by:string}
type Witness = Revision & {mapping_path:{mapping_id:number; review_sequence:number}[]}
type Origin = {component_id:number; invariants:Witness[]}
export type Impact = {id:number; base_id:number; target_id:number; report:{
  changes:{change:string; base:Origin[]; target:Origin[]}[]; changed_files?:string[];
  affected:(Revision & {base_tests:number[]; target_tests:number[]; target_test_candidates:number[]})[];
  changed_runtime_inputs:string[]; runtime_inputs_unknown:boolean
}}
export type Observation = {id:number; invariant_id:number; version:number; test_id:number; outcome:string}
export type Finding = {rule:string;message:string;path:string;line:number;citation:string}
export type Vertex = {id:string; label:string; kind:string; detail:string; change?:string; component?:Component; requirement?:Requirement; path?:string; observation?:Observation; finding?:Finding}
export type Edge = {mapping:Mapping; from:string; to:string; status:string; sequence:number}
export const cid = (id:number) => `c${id}`
export const rid = (r:Revision) => `r${r.invariant_id}.${r.version}`

export function buildGraph(components:Component[], requirements:Requirement[], mappings:Mapping[], impact:Impact|null, sid:number) {
  const nodes = new Map<string,Vertex>()
  for (const c of components) nodes.set(cid(c.component_id), {id:cid(c.component_id), label:c.qualified_name, kind:c.kind, detail:c.path, component:c})
  for (const r of requirements) nodes.set(rid(r), {id:rid(r), label:r.key, kind:'requirement', detail:`v${r.version} · ${r.title}`, requirement:r})
  const keep = new Set<string>()
  const hops = new Map<number,number>()
  if (impact) {
    const side = impact.target_id === sid ? 'target' : 'base'
    for (const change of impact.report.changes) for (const origin of change[side]) {
      const node = nodes.get(cid(origin.component_id))
      if (node) node.change = change.change
      keep.add(cid(origin.component_id))
      for (const witness of origin.invariants) for (const hop of witness.mapping_path)
        hops.set(hop.mapping_id, hop.review_sequence)
    }
    for (const r of impact.report.affected) {
      keep.add(rid(r))
      for (const test of side === 'base' ? r.base_tests : r.target_test_candidates) keep.add(cid(test))
    }
  }
  const edges:Edge[] = []
  for (const m of mappings) {
    if (impact && !hops.has(m.id)) continue
    const from = cid(m.dependency_id)
    const to = m.dependent_id !== null ? cid(m.dependent_id) : `r${m.invariant_id}.${m.version}`
    if (!nodes.has(from) || !nodes.has(to)) continue
    edges.push({mapping:m, from, to, status:impact ? 'confirmed' : m.status, sequence:hops.get(m.id) ?? m.sequence})
    keep.add(from)
    keep.add(to)
  }
  // Repository definitions are not snapshot members unless a mapping or report cites them.
  return {nodes:[...nodes.values()].filter(n => keep.has(n.id) || (!impact && n.component)), edges}
}

export function traceGraph(edges:Edge[], origin:string, depth:number) {
  const seen = new Set([origin])
  const traversed:Edge[] = []
  let level = [origin]
  const outgoing = new Map<string,Edge[]>()
  for (const edge of edges) {
    if (edge.status !== 'confirmed') continue
    if (!outgoing.has(edge.from)) outgoing.set(edge.from, [])
    outgoing.get(edge.from)!.push(edge)
  }
  for (let step=0; step<depth && level.length; step++) {
    const next:string[] = []
    for (const id of level) for (const edge of outgoing.get(id) ?? []) {
      traversed.push(edge)
      if (!seen.has(edge.to)) { seen.add(edge.to); next.push(edge.to) }
    }
    level = next
  }
  return {nodes:seen, edges:traversed}
}

export function witnessEdges(impact:Impact, sid:number, origin:string, edges:Edge[], depth:number) {
  const byId = new Map(edges.map(e=>[e.mapping.id,e]))
  const found = new Set<Edge>()
  const side = sid===impact.target_id?'target':'base'
  for (const change of impact.report.changes) for (const entry of change[side]) {
    for (const witness of entry.invariants) {
      let distance:number|null = null
      for (const hop of witness.mapping_path) {
        const e = byId.get(hop.mapping_id)
        if (!e || e.sequence!==hop.review_sequence || e.status!=='confirmed') break
        if (distance===null && e.from===origin) distance=0
        if (distance!==null) {
          if (distance>=depth) break
          found.add(e)
          distance++
        }
      }
    }
  }
  return [...found]
}

/** Walk upstream from a requirement through confirmed mappings, never containment. */
export function mappedTests(nodes:Vertex[], edges:Edge[], requirement:string) {
  const upstream = traceGraph(edges.map(e=>({...e,from:e.to,to:e.from})),requirement,Infinity).nodes
  return nodes.filter(n=>n.kind==='test_candidate' && upstream.has(n.id))
}

export type SyntaxLink = {id:string; from:string; to:string; type:'imports'|'calls'|'declares';path:string;line:number;scope?:string}
export type Link = {id:string; from:string; to:string; type:'contains'|'mapping'|'produced'|'observed for'|'reported at'|'runtime dispatch'|SyntaxLink['type']; reviewed?:Edge; path?:string;line?:number; scope?:string;run?:string; test?:string;events?:number}

export function attachRecords(model:ReturnType<typeof architecture>, observations:Observation[], findings:Finding[], scanId?:number) {
  const vertices=model.vertices
  for (const e of observations) {
    const test=cid(e.test_id), requirement=rid(e)
    if (!vertices.has(test) && !vertices.has(requirement)) continue
    const id=`evidence:${e.id}`
    vertices.set(id,{id,kind:'evidence',label:`Evidence #${e.id}`,detail:e.outcome,observation:e})
    if (vertices.has(test)) model.links.push({id:`produced:${e.id}`,from:test,to:id,type:'produced'})
    if (vertices.has(requirement)) model.links.push({id:`observed:${e.id}`,from:id,to:requirement,type:'observed for'})
  }
  findings.forEach((f,index)=>{
    const file=`file:${f.path}`
    if (!vertices.has(file)) return
    const id=`finding:${scanId}:${index}`
    vertices.set(id,{id,kind:'static finding',label:f.rule,detail:`${f.path}:${f.line}`,finding:f})
    model.links.push({id:`at:${id}`,from:id,to:file,type:'reported at'})
  })
}
export type Row = {node:Vertex; link?:Link}
export function architecture(nodes:Vertex[], edges:Edge[], files:{path:string}[], repository:string) {
  const root:Vertex = {id:'root', kind:'repository', label:repository.split('/').filter(Boolean).at(-1) ?? repository, detail:repository}
  const vertices = new Map<string,Vertex>([[root.id,root]])
  const links:Link[] = []
  const contain = (parent:string, child:Vertex) => {
    vertices.set(child.id,child)
    links.push({id:`contains:${child.id}`,type:'contains',from:parent,to:child.id})
  }
  for (const {path} of files) contain(root.id,{id:`file:${path}`,kind:'file',label:path,detail:'Indexed source file',path})
  for (const n of nodes) {
    const parent = n.component && `file:${n.component.path}`
    if (parent && vertices.has(parent)) contain(parent,n)
    else vertices.set(n.id,n)
  }
  for (const e of edges) links.push({id:`e${e.mapping.id}`,type:'mapping',from:e.from,to:e.to,reviewed:e})
  return {vertices,links,root}
}

// Page relationships, rather than slicing nodes and dropping cross-page edges.
export const pageSize = 6
export function pageRows(rows:Row[], page:number) {
  const count = Math.max(1,Math.ceil(rows.length/pageSize))
  const current = Math.min(page,count-1)
  return {count,current,rows:rows.slice(current*pageSize,(current+1)*pageSize)}
}
