'use strict';
// Optical correction in the isolated content world. No network or key access.
globalThis.veilGridRepair=(()=>{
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
    let active=false,highest=0
    const packed=(a,level,n)=>{
      const row=new Uint8Array(n)
      for(let j=0;j<n*8;j++) if(a[j]>=level) row[j>>3]|=128>>(j&7)
      return row
    }
    function group(g){
      let state=groups.get(g)
      if(state)return state
      if(groups.size>=4)groups.delete(groups.keys().next().value)
      state={g,rows:new Map(),n:0,good:0,last:0}
      groups.set(g,state)
      return state
    }
    function save(state,row){
      if(state.rows.get(row[7])?.clean)return
      highest=Math.max(highest,state.g)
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
    function repair(state,end=false){
      if(!active||state.good>=24||state.rows.size<26||(!end&&state.n-state.last<9))return
      state.last=state.n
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
      if(end)for(const state of groups.values())repair(state,true)
      return extra.splice(0)
    },clear(){active=false;highest=0;repeats.clear();groups.clear();extra.length=0}}
  }

  // The systematic Cauchy transport in fec.py is a scaled Reed-Solomon
  // code. Work down each byte column, so a damaged cell costs only that
  // column a repair symbol. No content key is used at the transport layer.
  function repairColumns(rows) {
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
    columns: for(let c=8;c<446;c++) {
      let clean=true
      for(let k=0;k<parity;k++){
        const factors=checks[k]
        let y=0
        for(let i=0;i<n;i++)y^=mul(factors[i],out[i][c])
        synd[k]=y
        if(y)clean=false
      }
      if(clean)continue
      // Berlekamp-Massey over the received (punctured) evaluation set.
      C.fill(0);C[0]=1;B.fill(0);B[0]=1
      let L=0,shift=1,b=1
      for(let k=0;k<parity;k++){
        let d=synd[k]
        for(let j=1;j<=L;j++)d^=mul(C[j],synd[k-j])
        if(d===0){shift++;continue}
        E.set(C)
        const scale=mul(d,inv(b))
        for(let j=0;j+shift<=parity;j++)C[j+shift]^=mul(scale,B[j])
        if(2*L<=k){L=k+1-L;B.set(E);b=d;shift=1}
        else shift++
      }
      if(!L||2*L>parity)continue columns
      roots.length=0
      for(let i=0;i<n;i++){
        let y=1
        for(let k=1;k<=L;k++)y=mul(y,locations[i])^C[k]
        if(!y)roots.push(i)
      }
      if(roots.length!==L || roots.some(i=>rows[i].clean))continue columns
      // Interpolate the error magnitudes at the located symbols.
      for(const i of roots){
        p.fill(0);p[0]=1
        let den=checks[0][i],deg=0
        for(const j of roots)if(j!==i){
          const x=locations[j]
          den=mul(den,locations[i]^x)
          for(let k=++deg;k>=0;k--)p[k]=(k?p[k-1]:0)^mul(x,p[k])
        }
        let numerator=0
        for(let k=0;k<L;k++)numerator^=mul(p[k],synd[k])
        if(!den)return []
        const correction=mul(numerator,inv(den))
        out[i][c]^=correction
        for(let k=0;k<parity;k++)synd[k]^=mul(checks[k][i],correction)
      }
      if(synd.some(v=>v))for(const i of roots)out[i][c]=rows[i].row[c]
    }
    // CRC bytes were observed and are never rewritten. The existing
    // collector takes only intact packets and still authenticates the object.
    return out.filter((row,i)=>!rows[i].clean&&valid(row,24,2**32,34))
  }
  return Object.freeze({temporal});
})();
