import assert from 'node:assert/strict'
import {spawn} from 'node:child_process'
import {existsSync} from 'node:fs'
import {mkdtemp, rm} from 'node:fs/promises'
import {createServer} from 'node:http'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import process from 'node:process'
import {test} from 'node:test'
import {build} from 'esbuild'

const browser = process.env.CHROME_BIN || '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge'
test('large report: selecting a symbol changes its requirement, inspector, evidence and graph links', {skip: !existsSync(browser)}, async () => {
  const changes = Array.from({length:1981}, (_,i) => {
    const invariant = {invariant_id:i+1, version:1, key:`Requirement ${i+1}`, mapping_path:[]}
    return {path:'requests/api.py', kind:'function', qualified_name:`symbol_${i}`, change:'modified',
      base:[{component_id:i+10, invariants:[invariant]}], target:[{component_id:i+20, invariants:[invariant]}]}
  })
  const saved = {id:7, base_id:1, target_id:2, report:{base_commit:'abc',target_commit:'def',changes,
    changed_files:['requests/api.py'],affected:[1,2].map(invariant_id => ({invariant_id,version:1,base_tests:[],target_tests:[],target_test_candidates:[]})),
    changed_runtime_inputs:[], diagnostics:{base:{},target:{}}}}
  const bundle = await build({stdin:{resolveDir:import.meta.dirname, loader:'tsx',contents:`
    import React from 'react'
    import {createRoot} from 'react-dom/client'
    import Comparison from './Comparison'
    createRoot(document.querySelector('main')).render(<Comparison snapshots={[1,2].map(id=>({id,repository_id:1,path:'/repo/requests',index_version:'a',git_commit:'abc'}))}/>)
    async function check() {
      const wait = () => new Promise(r=>setTimeout(r,20))
      const find = async fn => {for(let i=0;i<180;i++){if(fn()) return fn();await wait()}throw Error('Element not found: '+fn)}
      const symbol = await find(()=>Array.from(document.querySelectorAll('.comparison-symbols button')).find(b=>b.textContent.includes('symbol_1modified')))
      if(document.querySelectorAll('.comparison-symbols button').length > 15) throw Error('Unbounded symbol tree')
      symbol.click()
      await find(()=>document.querySelector('.comparison-impact th[scope=row]')?.textContent.includes('Requirement 2'))
      await find(()=>document.querySelector('a[href="/graph?sid=1&impact=7&component=11"]'))
      await find(()=>document.querySelector('a[href="/graph?sid=2&impact=7&component=21"]'))
      await find(()=>document.querySelector('a[href="/verification?sid=2&evidence=91"]'))
      if(document.querySelector('.comparison-impact').textContent.includes('Requirement 1')) throw Error('Unfiltered table')
      document.body.dataset.result='passed'
    }
    check().catch(e=>document.body.dataset.result=e.message)`},bundle:true,write:false,jsx:'automatic',loader:{'.css':'empty'},define:{'process.env.NODE_ENV':'"production"'}})
  const server = createServer((req,res) => {
    if(req.url==='/bundle.js'){res.setHeader('Content-Type','application/javascript');res.end(bundle.outputFiles[0].contents);return}
    if(req.url.startsWith('/comparisons')){res.setHeader('Content-Type','text/html');res.end('<main></main><script src="/bundle.js"></script>');return}
    res.setHeader('Content-Type','application/json')
    const history = {impact:[],assessments:[],scans:[],evidence:req.url.includes('/2/')?[{id:91,invariant_id:2,version:1,test_id:31,outcome:'passed'}]:[]}
    if (req.url.startsWith('/api/impact/7/diff?')) {
      res.end(JSON.stringify({lines:[], limited:false, origins:[1,2].map(sid=>({sid,present:true,sha256:null}))}))
      return
    }
    res.end(JSON.stringify(req.url==='/api/impact/7'?saved:req.url.endsWith('/history')?history:[]))
  })
  const profile = await mkdtemp(join(tmpdir(),'comparison-browser-'))
  try {
    await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve))
    const origin = `http://127.0.0.1:${server.address().port}`
    const child = spawn(browser,['--headless','--disable-gpu','--no-first-run',`--user-data-dir=${profile}`,'--window-size=1440,900',
      '--virtual-time-budget=6000','--dump-dom',`${origin}/comparisons?impact=7`],{stdio:['ignore','pipe','ignore'],timeout:30000})
    let html=''
    child.stdout.on('data',chunk=>{html+=chunk})
    const code=await new Promise((resolve,reject)=>{child.once('error',reject);child.once('close',resolve)})
    assert.equal(code,0)
    assert.match(html,/data-result="passed"/)
  } finally {
    server.closeAllConnections()
    server.close()
    await rm(profile,{recursive:true,force:true,maxRetries:3})
  }
})
