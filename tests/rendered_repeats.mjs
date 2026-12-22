// Reproducible visible-frame transport tests. No network, browser profile,
// movie, issuer or viewing key required. Run against both built packages.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {join} from 'node:path'
import {execFileSync} from 'node:child_process'
import vm from 'node:vm'

const vector=execFileSync(process.env.PYTHON || 'python3',['-B','-c',`
import sys,zlib
import fec
import numpy as np
data=np.random.default_rng(3634).integers(0,256,(24,438),dtype=np.uint8)
for i,shard in enumerate(fec.product(fec.generator(10),data)):
    row=fec.HEADER.pack(b'OD',24,0,i)+shard.tobytes()
    sys.stdout.buffer.write(row+fec.CRC.pack(zlib.crc32(row)))
`])
assert.equal(vector.length,34*450)
const source=Array.from({length:34},(_,j)=>vector.subarray(j*450,j*450+450))
const packages=process.argv.slice(2)
assert(packages.length)
for(const directory of packages){
  const env=vm.createContext({})
  for(const file of ['grid-rows.js','grid-repair.js']){
    const script=readFileSync(join(directory,file),'utf8')
    vm.runInContext(script,env,{filename:file})
  }
  const {valid,erasures}=env.veilGridRows
  for(const row of source)assert(valid(row,24,1,34))
  const header=(channel,level)=>{
    let value=0
    for(let j=0;j<24;j++)value=value*2+Number(channel[j]>=level)
    return value
  }
  function test({repeat=1,noise=false,corrupt=false,copies=1,count=34}) {
    // Supply per-cell luma after geometric resampling. All copies of a
    // single displayed frame must count as one physical observation.
    const levels=new Uint8Array(3600),rgba=new Uint8Array(240*135*4)
    const soft=env.veilGridRepair.temporal(()=>[levels,levels,levels],header)
    const found=new Map()
    function accept(row){
      assert(valid(row,24,1,34))
      assert(source[row[7]].equals(row),'A corrupted row was accepted')
      found.set(row[7],row.subarray(8,-4))
    }
    let seed=317
    function random(){
      seed=(Math.imul(seed,1664525)+1013904223)>>>0
      return seed/4294967296
    }
    for(let pass=0;pass<repeat && found.size<24;pass++){
      for(let j=0;j<count && found.size<24;j++){
        const row=Uint8Array.from(source[j])
        if(corrupt && j>=23)row[449]^=1
        if(noise && (j>=13 || j%4===3)){
          // Whole cells are intermittently replaced. The best rendition
          // depends on both the observation and the shard being sent.
          const p=(pass+j)%5<3 ? .20 : (j%2===0 ? .008 : .045)
          for(let bit=64;bit<3568;bit++)if(random()<p)row[bit>>3]^=128>>(bit&7)
        }
        for(let b=0;b<3600;b++)levels[b]=(row[b>>3]&(128>>(b&7)))?174:26
        const ok=valid(row,24,1,34)
        if(ok)accept(row)
        for(let i=0;i<copies;i++){
          const single=soft.observe(rgba,ok?[row]:[])
          if(single)accept(single)
          for(const recovered of soft.drain())accept(recovered)
        }
      }
    }
    for(const row of soft.drain(true))accept(row)
    soft.clear()
    assert(!soft.suspected())
    if(found.size>=24){
      const recovered=erasures(found)
      for(let i=0;i<24;i++)assert(source[i].subarray(8,-4).equals(recovered[i]))
    }
    return found.size
  }
  assert.equal(test({count:23,repeat:4,copies:2}),23)
  assert.equal(test({corrupt:true,repeat:3}),23)
  assert.equal(test({count:24}),24)
  assert(test({noise:true,repeat:6,copies:3})>=24)
  console.log(directory,'PASS repeated optical rows, erasures, corruption and duplicate polls')
}
