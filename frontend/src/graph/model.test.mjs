import test from 'node:test'
import assert from 'node:assert/strict'
import {architecture,buildGraph,pageRows,traceGraph,witnessEdges} from './model.ts'

const components = [1,2,3].map(component_id=>({component_id,qualified_name:`component ${component_id}`,kind:'function',path:'app.py'}))
const revision = {invariant_id:4,version:1,key:'auth'}
const mappings = [
  {id:5,dependency_id:1,dependent_id:2,status:'rejected',sequence:2},
  {id:6,dependency_id:2,dependent_id:null,...revision,status:'confirmed',sequence:1},
  {id:7,dependency_id:2,dependent_id:1,status:'confirmed',sequence:1}
]
test('depth counts directed hops and stops through cycles',()=>{
  const graph = buildGraph(components,[revision],mappings,null,10)
  for (const status of ['rejected','pending']) {
    assert.deepEqual([...traceGraph([{...graph.edges[0],status},...graph.edges.slice(1)],'c1',Infinity).nodes],['c1'])
  }
  const confirmed = graph.edges.map(e=>({...e,status:'confirmed'}))
  assert.deepEqual([...traceGraph(confirmed,'c1',1).nodes],['c1','c2'])
  assert.deepEqual([...traceGraph(confirmed,'c1',Infinity).nodes],['c1','c2','r4.1'])
})
test('root includes indexed files without entities; membership follows snapshot paths only',()=>{
  const graph = buildGraph(components,[revision],mappings,null,10)
  const model = architecture(graph.nodes,graph.edges,[{path:'app.py'},{path:'empty.py'}],'/project')
  assert.deepEqual(model.links.filter(l=>l.from==='root').map(l=>l.to),['file:app.py','file:empty.py'])
  assert.equal(model.links.filter(l=>l.from==='file:app.py' && l.type==='contains').length,3)
  assert.ok(!model.links.some(l=>l.type==='contains' && l.to==='r4.1'))
})
test('large relationship sets can be browsed completely in bounded pages',()=>{
  const rows = Array.from({length:1901},(_,i)=>({node:{id:String(i)}}))
  const result = []
  for (let p=0;p<pageRows(rows,0).count;p++) {
    const slice=pageRows(rows,p)
    assert.ok(slice.rows.length<=6)
    result.push(...slice.rows)
  }
  assert.deepEqual(result,rows)
})
test('report uses its recorded side and review sequence, including isolated candidates without invented edges',()=>{
  const impact = {base_id:8,target_id:10,report:{
    changes:[{change:'modified',target:[{component_id:1,invariants:[{mapping_path:[{mapping_id:5,review_sequence:1},{mapping_id:6,review_sequence:1}]}]}],base:[]}],
    affected:[{...revision,base_tests:[],target_test_candidates:[3]}]
  }}
  const target = buildGraph(components,[revision],mappings,impact,10)
  assert.deepEqual(target.edges.map(e=>[e.mapping.id,e.status,e.sequence]),[[5,'confirmed',1],[6,'confirmed',1]])
  assert.deepEqual(witnessEdges(impact,10,'c1',target.edges,1).map(e=>e.mapping.id),[5])
  assert.deepEqual(witnessEdges(impact,10,'c2',target.edges,Infinity).map(e=>e.mapping.id),[6])
  assert.deepEqual(witnessEdges(impact,8,'c2',target.edges,Infinity),[])
  assert.equal(target.nodes.find(n=>n.id==='c1').change,'modified')
  assert.ok(target.nodes.some(n=>n.id==='c3'))
  assert.deepEqual(buildGraph(components,[revision],mappings,impact,8).edges,[])
})
