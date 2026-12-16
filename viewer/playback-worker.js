'use strict'
// Virtual media is deliberately ephemeral. No cache, key, signed URL or metadata
// database. Only the controlling Watch tab can supply authenticated bytes.
const sessions=new Map()
const valid=id=>typeof id==='string'&&/^[0-9a-f]{32}$/.test(id)
self.addEventListener('install',e=>e.waitUntil(self.skipWaiting()))
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()))
self.addEventListener('message',event=>{
  const id=event.data?.id,client=event.source?.id
  if(!valid(id)||!client)return
  if(event.data.type==='open'){
    sessions.set(id,client)
    event.ports[0]?.postMessage(true)
  }
  if(event.data.type==='close'&&sessions.get(id)===client)sessions.delete(id)
})
async function ask(client,data){
  const channel=new MessageChannel()
  let timer
  try{
    return await new Promise((resolve,reject)=>{
      timer=setTimeout(()=>reject(Error('Read timed out')),35000)
      channel.port1.onmessage=e=>resolve(e.data)
      client.postMessage(data,[channel.port2])
    })
  }finally{clearTimeout(timer);channel.port1.close()}
}
async function respond(event,id){
  const request=event.request
  const owner=sessions.get(id)||event.clientId
  if(!owner||(event.clientId&&event.clientId!==owner))return new Response(null,{status:404})
  const client=await self.clients.get(owner)
  if(!client){sessions.delete(id);return new Response(null,{status:410})}
  const {size,chunk,mime}=await ask(client,{type:'describe',id})
  if(!Number.isSafeInteger(size)||size<=0||!Number.isInteger(chunk)||chunk<1||chunk>1048576||
      !['video/mp4','video/webm'].includes(mime))return new Response(null,{status:422})
  const range=request.headers.get('Range')
  let start=0,stop=size
  if(range!==null){
    const m=/^bytes=(\d{0,16})-(\d{0,16})$/.exec(range)
    if(m&&(m[1]||m[2])){
      if(m[1]){
        start=Number(m[1])
        if(m[2])stop=Math.min(size,Number(m[2])+1)
      }else start=Math.max(0,size-Number(m[2]))
    }else start=size
    if(start>=stop)return new Response(null,{status:416,headers:{'Content-Range':'bytes */'+size}})
  }
  const headers={'Content-Type':mime,'Content-Length':String(stop-start),'Accept-Ranges':'bytes',
    'Cache-Control':'private, no-store','Cross-Origin-Resource-Policy':'same-origin'}
  if(range)headers['Content-Range']='bytes '+start+'-'+(stop-1)+'/'+size
  let at=start,canceled=false
  const body=request.method==='HEAD'?null:new ReadableStream({
    async pull(controller){
      if(canceled)return
      const index=Math.floor(at/chunk),offset=index*chunk,end=Math.min(stop,offset+chunk)
      const bytes=await ask(client,{type:'read',id,index,start:at-offset,end:end-offset})
      if(canceled)return
      if(!(bytes instanceof Uint8Array)||bytes.length!==end-at)throw Error('Media authentication failed')
      at=end;controller.enqueue(bytes)
      if(at>=stop)controller.close()
    },
    cancel(){canceled=true}
  },{highWaterMark:0})
  return new Response(body,{status:range?206:200,headers})
}
self.addEventListener('fetch',event=>{
  const url=new URL(event.request.url)
  if(url.origin!==self.location.origin||!url.pathname.startsWith('/_odrm_media/'))return
  const id=url.pathname.slice('/_odrm_media/'.length)
  if(!valid(id)||!['GET','HEAD'].includes(event.request.method)){
    event.respondWith(new Response(null,{status:404}));return
  }
  event.respondWith(respond(event,id).catch(()=>new Response(null,{status:503})))
})
