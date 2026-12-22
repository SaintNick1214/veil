'use strict';
// Optical correction in the isolated content world. No network or key access.
globalThis.veilGridRepair=(()=>{
  // Keep arithmetic in this isolated context during the per-cell loops.
  const math=Math
  const {valid}=globalThis.veilGridRows;
  const exp = new Uint8Array(510), log=new Uint8Array(256)
  for (let i=0, x=1; i<255; i++) {
    exp[i]=exp[255+i]=x
    log[x]=i
    x<<=1
    if (x & 256) x^=0x11d
  }
  const mul=(a,b)=>a && b ? exp[log[a]+log[b]] : 0
  const inv=a=>a ? exp[255-log[a]] : 0
  function groupIndex(packet) {
    return new DataView(packet.buffer,packet.byteOffset,packet.byteLength).getUint32(3)
  }

  function temporal(coarseSamples,header) {
    const groups=new Map(),extra=[],repeats=new Set()
    let active=false,highest=0,lastRow=-1
    const packed=(a,level,n)=>{
      const row=new Uint8Array(n)
      for(let j=0;j<n*8;j++) if(a[j]>=level) row[j>>3]|=128>>(j&7)
      return row
    }
    function group(g){
      let state=groups.get(g)
      if(state)return state
      if(groups.size>=4)groups.delete(groups.keys().next().value)
      state={g,views:new Map(),viewCount:0,lastVote:0,rows:new Map(),n:0,good:0,last:0}
      groups.set(g,state)
      return state
    }
    function save(state,row){
      if(state.rows.get(row[7])?.clean)return
      highest=math.max(highest,state.g)
      state.rows.set(row[7],{row,clean:true})
      state.good++
    }
    // Modest local contrast correction compensates for cell edges blended
    // by spatial resampling. Do not alter already verified samples.
    function estimate({sum,n},strength){
      const dst=new Uint8Array(450)
      const level=126*3*n
      for(let j=0;j<3600;j++){
        const v=sum[j]
        const near=sum[j%80===0?j:j-1]+sum[j%80===79?j:j+1]+sum[j<80?j:j-80]+sum[j>=3520?j:j+80]
        if(v+strength*(v-near*.25)>=level)dst[j>>3]|=128>>(j&7)
      }
      return dst
    }
    // The same physical Grid row may be broadcast many times. A codec
    // sometimes copies complete, high-contrast blocks from a neighbour.
    // Keep a compact transport-only vote history, keyed by its row header.
    // No decoded pixels or secret material leave this observer.
    function remember(state,row) {
      const pos=row[7]
      if(pos>=34||state.good>=24||state.rows.get(pos)?.clean)return
      let variants=state.views.get(pos)
      if(!variants)state.views.set(pos,variants=[])
      if(variants.length>=10)variants.shift()
      variants.push(row)
      state.viewCount++
      if(pos>=29 && state.viewCount-state.lastVote>=6)state.due=true
    }
    function consensus(views,sharpness) {
      const n=views.length
      const support=new Uint8Array(3600)
      for(const v of views)for(let b=64;b<3600;b++)support[b]+=(v[b>>3]>>(7-(b&7)))&1
      const weights=new Float32Array(n)
      let sum=0
      for(let i=0;i<n;i++){
        const v=views[i]
        let same=0
        for(let b=64;b<3568;b++)same+=(v[b>>3]&(128>>(b&7)))?support[b]:n-support[b]
        weights[i]=math.exp((same/3504-n)*sharpness*6/n)
        sum+=weights[i]
      }
      const row=views[0].slice(0,8)
      const combined=new Uint8Array(450)
      combined.set(row)
      const confidence=new Float32Array(450).fill(1)
      for(let b=64;b<3600;b++){
        const byte=b>>3,mask=128>>(b&7)
        let value=0
        for(let i=0;i<n;i++)value+=(views[i][byte]&mask)?weights[i]:-weights[i]
        if(value>=0)combined[byte]|=mask
        confidence[byte]=math.min(confidence[byte],math.abs(value)/sum)
      }
      if(n===1)confidence.fill(.2)
      return {row:combined,confidence,clean:false}
    }
    // The cleanest pass changes as encoders distribute bits between frames.
    // First solve columns bounded by the advertised parity. Compare every
    // repeat against these usable columns before combining the others.
    function weighted(views,reference,ok,gain) {
      const row=views[0].slice()
      const confidence=new Float32Array(450).fill(100)
      const bits=x=>{
        x-=(x>>>1)&85
        x=(x&51)+((x>>>2)&51)
        return (x+(x>>>4))&15
      }
      const rate=views.map(v=>{
        let count=0,wrong=0
        for(let c=8;c<446;c++)if(ok[c]){wrong+=bits(v[c]^reference[c]);count+=8}
        return (wrong+.5)/(count+1)
      })
      const min=math.min(...rate),mean=rate.reduce((a,b)=>a+b,0)/rate.length
      const cells=new Float32Array(3600),factor=math.log(1/math.max(.0001,min))
      const weights=rate.map(r=>math.exp(-gain*(r-min)))
      const sum=weights.reduce((a,b)=>a+b,0)
      row.fill(0,8)
      for(let b=64;b<3600;b++) {
        const c=b>>3,mask=128>>(b&7)
        let y=0
        for(let i=0;i<views.length;i++)y+=(views[i][c]&mask)?weights[i]:-weights[i]
        if(y>=0)row[c]|=mask
        confidence[c]=math.min(confidence[c],math.abs(y)/sum-6*min-2*mean)
        cells[b]=math.abs(y)/sum*factor
      }
      return {row,clean:false,confidence,views,cells}
    }
    function mergeRepeats(state,end) {
      if(state.good>=24||(!end && state.viewCount-state.lastVote<20) || state.viewCount===state.lastVote && state.lastGood===state.good)return
      let count=0
      for(const [pos,views] of state.views)if(!state.rows.get(pos)?.clean && views.length>=2)count++
      if(count<1)return
      state.lastGood=state.good
      state.lastVote=state.viewCount
      const input=[]
      for(let j=0;j<34;j++){
        const entry=state.rows.get(j)
        if(entry?.clean)input.push(entry)
        else if(state.views.has(j))input.push(consensus(state.views.get(j),7))
      }
      if(input.length<26)return
      function receive(packets) {
        for(const row of packets) {
          if(state.rows.get(row[7])?.clean)continue
          save(state,row);extra.push(row)
        }
      }
      const trace={good:new Uint8Array(450)}
      receive(repairColumns(input,false,trace))
      if(state.good>=24)return
      const solved=trace.good.reduce((a,b)=>a+b,0)
      if(solved>50 && solved<438) {
        for(const gain of [22,11,40]){
          const revised=input.map((e,i)=>{
            const pos=e.row[7],now=state.rows.get(pos)
            if(now?.clean)return now
            return weighted(state.views.get(pos),trace.out[i],trace.good,gain)
          })
          receive(repairColumns(revised,true,null,true))
          if(state.good>=24)return
        }
      }
      receive(repairColumns(input,true))
    }
    function repair(state,end=false){
      if(!active||state.good>=24||(!end&&state.n-state.last<9))return
      state.last=state.n
      mergeRepeats(state,end)
      if(state.good>=24||state.rows.size<26)return
      for(const factor of [0.23,0,.4]){
        const input=[]
        for(const [j,f] of state.rows){
          if(f.clean){input.push(f);continue}
          const row=estimate(f,factor)
          if(headerFrom(row)!==0x4f4418||groupIndex(row)!==state.g||row[7]!==j)continue
          input.push({row,clean:false})
        }
        if(input.length<26)continue
        for(const row of repairColumns(input)){
          save(state,row);extra.push(row)
        }
        if(state.good>=24)break
      }
    }
    function headerFrom(row){return (row[0]<<16)|(row[1]<<8)|row[2]}
    function observe(rgba,rows){
      const low=rows.find(r=>r[2]===24)
      if (low) {
        active=true
        lastRow=groupIndex(low)*34+low[7]
        const state=group(groupIndex(low))
        if(state.good>=24)return null
        state.n++
        save(state,low)
        repair(state)
        return null
      }
      if(rgba.length!==240*135*4)return null
      // The first 24 cells must match the VEIL transport magic. Do not
      // retain unrecognized video or present a result based on this hint.
      const upper=coarseSamples(rgba,24)
      if(!upper.some(ch=>[126,100,112,94,116,136].some(c=>header(ch,c)===0x4f4418)))return null
      const [center,mean,weighted]=coarseSamples(rgba,3600)

      // The fine layer may be padding. Estimate both luma centers for
      // this particular row before accumulating repeats across renditions.
      let bright=0,dark=0,ones=0
      for(let k=64;k<3568;k++){
        const y=2*mean[k]+center[k]
        if(y>=336){bright+=y;ones++}else dark+=y
      }
      const mid=ones&&ones<3504?(bright/ones+dark/(3504-ones))/6:100
      const levelNow=mid>112?126:100
      const correction=3*(126-levelNow)
      const body=new Uint16Array(3600)
      for(let k=0;k<3600;k++)body[k]=2*mean[k]+center[k]
      const frame=packed(body,3*levelNow,450)
      if(headerFrom(frame)===0x4f4418 && groupIndex(frame)<=highest+1 && frame[7]<34) {
        // Timers and video-frame callbacks may point at the same picture.
        // A duplicate poll must not count as a new independent repetition.
        const key=groupIndex(frame)*34+frame[7]
        if(lastRow===key)return null
        lastRow=key
        remember(group(groupIndex(frame)),frame)
      }
      // Compare a dispersed sample of body bits before combining repeats.
      // A damaged group number cannot displace unrelated, intact data.
      let f=null
      for(const entry of repeats){
        const level=126*3*entry.n
        let errors=0
        for(let j=0;j<144;j++){
          const index=64+(j*137)%3504
          if((entry.sum[index]>=level)!==(2*mean[index]+center[index]+correction>=378))errors++
          if(errors>28)break
        }
        if(errors<=28){f=entry;break}
      }
      if(!f){
        if(repeats.size>=136)repeats.delete(repeats.values().next().value)
        f={n:0,sum:new Int32Array(3600),g:null,j:-1}
        repeats.add(f)
      }else{repeats.delete(f);repeats.add(f)}
      if(f.n>=512){
        for(let k=0;k<3600;k++)f.sum[k]>>=1
        f.n>>>=1
      }
      f.n++
      for(let k=0;k<3600;k++)f.sum[k]+=2*mean[k]+center[k]+correction
      const h=packed(f.sum,126*3*f.n,8)
      const g=groupIndex(h),j=h[7]
      if(f.g!==null&&(f.g!==g||j!==f.j)&&groups.get(f.g)?.rows.get(f.j)===f)groups.get(f.g).rows.delete(f.j)
      if(headerFrom(h)!==0x4f4418||g>highest+1||j>=34)return null
      const state=group(g)
      if(state.good>=24)return null
      state.n++
      if(state.rows.get(j)?.clean)return null
      if(state.rows.get(j)!==f && state.rows.get(j)?.n>=f.n)return null
      state.rows.set(j,f);f.g=g;f.j=j
      const tryLevels=[126,123,129,120,132,117,135,114,138]
      for(const c of tryLevels){
        const row=packed(f.sum,c*f.n*3,450)
        if(!valid(row,24,2**32,34)||g!==groupIndex(row)||j!==row[7])continue
        active=true;save(state,row);repair(state);return row
      }
      repair(state)
      return null
    }
    return {observe,suspected:()=>active||repeats.size>=2,drain(end=false){
      for(const state of groups.values())if(end || state.due){state.due=false;repair(state,true)}
      return extra.splice(0)
    },clear(){active=false;highest=0;lastRow=-1;repeats.clear();groups.clear();extra.length=0}}
  }

  // The systematic Cauchy transport in fec.py is a scaled Reed-Solomon
  // code. Work down each byte column, so a damaged cell costs only that
  // column a repair symbol. No content key is used at the transport layer.
  function repairColumns(rows,adaptive=false,trace=null,search=false) {
    const n=rows.length, parity=n-24
    if(parity<1||parity>10)return []
    const seen=new Set(), locations=new Uint8Array(n)
    const checks=Array.from({length:parity},()=>new Uint8Array(n))
    const first=groupIndex(rows[0].row)
    for(let i=0;i<n;i++){
      const {row}=rows[i],pos=row[7]
      if(row.length!==450 || pos>=34 || seen.has(pos) || groupIndex(row)!==first)return []
      seen.add(pos)
      // Translation keeps the evaluation points nonzero and preserves
      // their pairwise XOR differences.
      const x=locations[i]=128^pos
      let a=1,b=1
      for(let j=0;j<24;j++)if(j!==pos)a=mul(a,pos^j)
      for(let j=0;j<n;j++)if(i!==j)b=mul(b,pos^rows[j].row[7])
      let v=mul(a,inv(b))
      for(let t=0;t<parity;t++){
        checks[t][i]=v
        v=mul(v,x)
      }
    }
    const out=rows.map(r=>r.row.slice())
    const synd=new Uint8Array(parity),C=new Uint8Array(parity+1),B=new Uint8Array(parity+1)
    const E=new Uint8Array(parity+1),p=new Uint8Array(parity+1)
    const roots=[]
    const work=new Uint8Array(parity),error=new Uint8Array(n)
    const order=rows.map((_,i)=>i).filter(i=>!rows[i].clean)
    // Late, badly compressed copies sometimes disagree only in a few
    // columns. Try small erasure sets among ambiguous symbols. A fixed
    // work budget per group bounds the cost on slow devices.
    let budget=search?5200:0
    function* patterns(order,c) {
      if(!adaptive){yield [];return}
      const max=math.min(parity,order.length)
      for(let count=parity%2;count<=max;count+=2){
        if(count===1||count===2)order.sort((a,b)=>rows[a].confidence[c]-rows[b].confidence[c])
        yield order.slice(0,count)
        if(!budget||!count||count>6||count>parity-4)continue
        const bound=math.min(10,order.length),index=Array.from({length:count},(_,i)=>i)
        while(budget>0){
          let k=count-1
          while(k>=0 && index[k]===bound-count+k)--k
          if(k<0)break
          ++index[k]
          for(k++;k<count;k++)index[k]=index[k-1]+1
          --budget
          yield index.map(n=>order[n])
        }
      }
    }
    // A damaged byte often has a single uncertain cell. When whole-byte
    // correction is insufficient, use the same published transport checks
    // as binary parity equations, erasing the least reliable cells first.
    // A CRC-checked row can never be selected for an erasure.
    const uncertain=order.slice(),head=parity*8,nb=uncertain.length*8
    let vectors=null,usable=search?12:0
    function softColumn(c) {
      if(!usable || nb<head || nb>176)return false
      --usable
      const width=math.ceil((head+nb)/32)
      if(!vectors){
        vectors=Array.from({length:nb},(_,bit)=>{
          const e=new Uint32Array(width)
          const i=uncertain[bit>>3],flag=128>>(bit&7)
          for(let k=0;k<parity;k++)e[k>>2]|=mul(checks[k][i],flag)<<(8*(k&3))
          e[(head+bit)>>5]|=1<<((head+bit)&31)
          return e
        })
      }
      const rates=new Float32Array(nb)
      for(let bit=0;bit<nb;bit++)
        rates[bit]=rows[uncertain[bit>>3]].cells[c*8+(bit&7)]
      const rank=Array.from({length:nb},(_,i)=>i).sort((a,b)=>rates[a]-rates[b])
      const pivots=new Array(head),value=new Uint32Array(width)
      function reduce(v){
        for(let k=0;k<math.ceil(head/32);k++){
          while(v[k]){
            const q=(k<<5)+31-math.clz32(v[k]&-v[k])
            if(q>=head)return -1
            const prior=pivots[q]
            if(!prior)return q
            for(let t=k;t<width;t++)v[t]^=prior[t]
          }
        }
        return -1
      }
      let have=0
      for(const b of rank){
        const v=vectors[b].slice(),k=reduce(v)
        if(k>=0){pivots[k]=v;if(++have===head)break}
      }
      if(have<head)return false
      for(let k=0;k<parity;k++)value[k>>2]|=synd[k]<<(8*(k&3))
      if(reduce(value)!==-1)return false
      work.set(synd)
      for(let j=0;j<uncertain.length;j++){
        const i=uncertain[j]
        error[i]=0
        for(let b=0;b<8;b++){
          const k=head+j*8+b
          if(value[k>>5]&(1<<(k&31)))error[i]|=128>>b
        }
        for(let k=0;k<parity;k++)work[k]^=mul(checks[k][i],error[i])
      }
      if(work.some(v=>v))return false
      let flips=0
      for(const i of uncertain)for(let x=error[i];x;x&=x-1)flips++
      if(flips>head*.29)return false
      for(const i of uncertain)out[i][c]^=error[i]
      return true
    }
    columns: for(let c=8;c<446;c++) {
      let clean=true
      for(let k=0;k<parity;k++){
        const factors=checks[k]
        let y=0
        for(let i=0;i<n;i++)y^=mul(factors[i],out[i][c])
        synd[k]=y
        if(y)clean=false
      }
      if(clean){if(trace)trace.good[c]=1;continue}

      // Generalized minimum-distance decoding. Treat the least reliable
      // symbols as erasures, retaining all verified symbols unchanged.
      let tried=false
      attempts:for(const erase of patterns(order,c)) {
        const drop=erase.length
        if(drop>=4&&!tried){tried=true;if(softColumn(c))continue columns}
        work.set(synd)
        let used=parity
        for(let e=0;e<drop;e++){
          const x=locations[erase[e]]
          --used
          for(let k=0;k<used;k++)work[k]=work[k+1]^mul(x,work[k])
        }
        C.fill(0);C[0]=1;B.fill(0);B[0]=1
        let L=0,shift=1,b=1
        for(let k=0;k<used;k++){
          let d=work[k]
          for(let j=1;j<=L;j++)d^=mul(C[j],work[k-j])
          if(d===0){shift++;continue}
          E.set(C)
          const scale=mul(d,inv(b))
          for(let j=0;j+shift<=used;j++)C[j+shift]^=mul(scale,B[j])
          if(2*L<=k){L=k+1-L;B.set(E);b=d;shift=1}
          else shift++
        }
        if(2*L>used)continue
        roots.length=0
        for(let i=0;i<n&&L;i++){
          let y=1
          for(let k=1;k<=L;k++)y=mul(y,locations[i])^C[k]
          if(!y)roots.push(i)
        }
        if(roots.length!==L || roots.some(i=>rows[i].clean))continue
        for(let j=0;j<drop;j++){
          if(roots.includes(erase[j]))continue attempts
          roots.push(erase[j])
        }
        // Interpolate error and erasure magnitudes from the original
        // syndrome. Check every transport equation before applying them.
        work.set(synd)
        for(const i of roots){
          p.fill(0);p[0]=1
          let den=checks[0][i],deg=0
          for(const j of roots)if(j!==i){
            const x=locations[j]
            den=mul(den,locations[i]^x)
            for(let k=++deg;k>=0;k--)p[k]=(k?p[k-1]:0)^mul(x,p[k])
          }
          let numerator=0
          for(let k=0;k<roots.length;k++)numerator^=mul(p[k],synd[k])
          if(!den)continue attempts
          error[i]=mul(numerator,inv(den))
          for(let k=0;k<parity;k++)work[k]^=mul(checks[k][i],error[i])
        }
        if(work.some(v=>v))continue
        for(const i of roots)out[i][c]^=error[i]
        if(trace&&!drop)trace.good[c]=1
        continue columns
      }
    }
    if(trace)trace.out=out
    // Only observed CRCs may be used. The existing
    // collector takes only intact packets and still authenticates the object.
    return out.filter((row,i)=>{
      if(rows[i].clean)return false
      if(valid(row,24,2**32,34))return true
      // A repeated transmission may have preserved the complete CRC in
      // one observation. Require a matching transmitted value as a unit.
      for(const observed of rows[i].views||[]){
        row.set(observed.subarray(446),446)
        if(valid(row,24,2**32,34))return true
      }
      return false
    })
  }
  return Object.freeze({temporal});
})();
