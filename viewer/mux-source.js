// Signed Mux highest.mp4 only. The worker receives public geometry and the
// time-limited download grant. It never sees the AES or Mux signing keys.
const grant=/^https:\/\/stream\.mux\.com\/[a-zA-Z0-9_-]{1,256}\/highest\.mp4\?token=[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+$/
const windowSize=4*1024*1024

export async function muxSource({url,n,repair=6},fail){
  if(typeof url!=='string'||url.length>8192||!grant.test(url))fail('Invalid signed Mux URL.')
  let total=0,base=0,bytes=new Uint8Array()
  const broken=()=>fail('Mux did not return a complete byte range.')
  async function request(start,length){
    const end=start+length
    const response=await fetch(url,{
      headers:{Range:'bytes='+start+'-'+(end-1)},mode:'cors',credentials:'omit',
      cache:'no-store',referrerPolicy:'no-referrer',redirect:'error'
    })
    if([401,403].includes(response.status))fail('Mux denied access. Ask for a new link.')
    const range=/^bytes (\d+)-(\d+)\/(\d+)$/.exec(response.headers.get('Content-Range')||'')
    const size=Number(range?.[3])
    if(response.status!==206||!range||!Number.isSafeInteger(size)||size<=start||
       (total&&size!==total)||+range[1]!==start||+range[2]!==Math.min(end,size)-1||
       Number(response.headers.get('Content-Length'))!==Math.min(end,size)-start||
       !response.body)broken()
    total=size
    const next=new Uint8Array(Math.min(end,total)-start),reader=response.body.getReader()
    let used=0
    for(;;){
      const {done,value}=await reader.read()
      if(done)break
      if(used+value.length>next.length){await reader.cancel();broken()}
      next.set(value,used);used+=value.length
    }
    if(used!==next.length)broken()
    bytes=next;base=start
  }
  // Fetch non-overlapping windows. At a boundary copy just the split sample.
  async function slice(at,length){
    const end=at+length
    if(!Number.isSafeInteger(at)||at<0||!Number.isSafeInteger(length)||length<=0||
       !Number.isSafeInteger(end)||end>total)broken()
    if(at>=base&&end<=base+bytes.length)return bytes.subarray(at-base,end-base)
    const tail=at>=base&&at<base+bytes.length?bytes.subarray(at-base):null
    const offset=tail?.length||0
    await request(at+offset,Math.max(windowSize,length-offset))
    if(!tail)return bytes.subarray(0,length)
    const piece=new Uint8Array(length)
    piece.set(tail);piece.set(bytes.subarray(0,length-offset),offset)
    return piece
  }
  await request(0,windowSize)
  // Only fast-start, single-track, non-fragmented H.264 from this adapter.
  // Bound untrusted box lengths by the carrier's maximum frame count.
  const maxHeader=1024*1024+128*(n*(24+repair)+32)
  let pos=0
  while(pos<Math.min(maxHeader,total)){
    const header=await slice(pos,8)
    const view=new DataView(header.buffer,header.byteOffset,8)
    let length=view.getUint32(0)
    const type=String.fromCharCode(...header.subarray(4))
    if(pos===0?type!=='ftyp':!['free','wide','skip','moov'].includes(type))
      fail('Expected a fast-start Mux MP4.')
    if(length===1){
      const more=await slice(pos+8,8)
      length=Number(new DataView(more.buffer,more.byteOffset,8).getBigUint64(0))
      if(length<16)broken()
    }
    if(!Number.isSafeInteger(length)||length<8||pos+length>maxHeader||pos+length>total)broken()
    pos+=length
    if(type==='moov'){
      const header=(await slice(0,pos)).slice().buffer
      let through=pos
      async function sample(chunk){
        const {offset,size}=chunk
        // Reject backward offsets and packets exceeding one uncompressed
        // 1080p RGBA frame before allocating or requesting more media.
        if(offset<through||size>1920*1080*4)broken()
        const data=await slice(offset,size)
        through=offset+size
        return data
      }
      return {header,sample}
    }
  }
  fail('Missing Mux movie index.')
}
