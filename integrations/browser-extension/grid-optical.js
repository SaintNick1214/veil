'use strict';
// The transport parity protects *public image samples*. It cannot attest to a
// movie's identity or contents. Return only complete, CRC-checked Grid rows to
// the existing reader. No origin, player, key or network access in this file.
function gridOpticalDecoder() {
  // Fixed degree-three quasi-cyclic parity graph shared with transcode_grid.py.
  // Each tuple is a column and a cyclic shift. The last one or two columns
  // of each layer carry the running parity. No sender-controlled allocation.
  const rows=[
    [[70,339],[69,164],[37,119],[34,601],[64,339],[1,643],[4,806],[63,542],[13,653],[29,28],[115,691],[121,404],[144,0]],
    [[2,35],[134,850],[19,450],[86,818],[95,816],[29,879],[140,511],[56,317],[18,184],[37,581],[126,328],[131,47],[144,0],[145,0]],
    [[129,570],[99,381],[111,619],[25,881],[100,125],[74,36],[123,273],[26,238],[49,823],[136,777],[107,298],[12,60],[145,0],[146,0]],
    [[15,795],[89,129],[119,232],[49,111],[25,36],[42,347],[87,76],[120,229],[70,596],[76,233],[98,472],[133,324],[146,0],[147,0]],
    [[54,680],[92,764],[130,819],[50,368],[106,47],[97,339],[67,560],[143,675],[90,729],[17,875],[26,236],[19,573],[147,0],[148,0]],
    [[140,891],[101,826],[115,512],[137,183],[68,704],[11,265],[78,184],[58,323],[42,8],[105,170],[36,58],[99,878],[148,0],[149,0]],
    [[128,350],[13,761],[113,728],[91,722],[88,343],[8,208],[126,701],[133,737],[62,233],[94,303],[79,709],[78,193],[149,0],[150,0]],
    [[77,465],[95,541],[1,145],[97,431],[96,493],[83,266],[49,890],[71,409],[2,182],[89,145],[31,823],[34,834],[150,0],[151,0]],
    [[20,707],[121,531],[122,807],[116,421],[24,407],[105,271],[82,638],[107,46],[130,318],[10,431],[0,117],[48,804],[151,0],[152,0]],
    [[24,23],[141,724],[46,196],[59,889],[136,365],[27,150],[110,554],[6,533],[72,405],[75,879],[65,540],[71,182],[152,0],[153,0]],
    [[10,765],[16,828],[73,224],[88,758],[35,621],[22,564],[118,601],[19,395],[113,28],[9,618],[52,253],[68,805],[153,0],[154,0]],
    [[109,526],[47,645],[44,213],[40,653],[79,755],[85,406],[62,465],[53,558],[28,437],[95,156],[101,390],[25,347],[154,0],[155,0]],
    [[90,384],[112,446],[79,745],[117,807],[81,189],[2,334],[98,104],[70,591],[127,35],[41,880],[57,60],[83,637],[155,0],[156,0]],
    [[28,151],[102,127],[60,202],[21,538],[66,471],[129,705],[12,457],[135,743],[118,73],[64,738],[112,426],[119,759],[156,0],[157,0]],
    [[4,806],[123,14],[81,485],[127,813],[13,286],[0,686],[131,780],[112,743],[87,421],[114,655],[7,851],[44,649],[157,0],[158,0]],
    [[84,763],[26,426],[72,387],[66,374],[122,184],[47,354],[116,711],[94,616],[120,46],[67,271],[77,641],[86,434],[158,0],[159,0]],
    [[85,453],[87,855],[110,352],[58,722],[69,506],[134,267],[86,338],[45,123],[24,750],[88,18],[32,893],[125,591],[159,0],[160,0]],
    [[132,483],[107,8],[124,64],[56,430],[113,353],[41,664],[44,434],[40,438],[80,229],[84,74],[74,427],[63,761],[160,0],[161,0]],
    [[3,668],[62,556],[83,46],[52,508],[55,864],[90,696],[117,747],[102,703],[96,747],[110,299],[104,70],[109,9],[161,0],[162,0]],
    [[43,185],[80,768],[126,83],[32,810],[23,482],[84,605],[3,124],[121,370],[137,200],[27,386],[22,31],[30,242],[162,0],[163,0]],
    [[78,32],[12,295],[64,104],[135,895],[72,480],[103,403],[93,57],[115,283],[8,638],[91,692],[92,27],[4,877],[163,0],[164,0]],
    [[104,675],[33,2],[93,806],[39,252],[5,549],[141,696],[30,767],[17,778],[20,739],[128,820],[111,762],[47,51],[164,0],[165,0]],
    [[131,136],[106,483],[6,755],[17,135],[48,311],[80,13],[34,141],[132,365],[55,573],[1,379],[139,363],[5,274],[165,0],[166,0]],
    [[68,165],[82,301],[142,674],[23,267],[65,527],[7,313],[54,758],[127,323],[21,236],[40,744],[11,374],[45,250],[166,0],[167,0]],
    [[98,471],[7,892],[94,524],[36,635],[125,872],[114,44],[128,264],[137,280],[3,10],[58,894],[116,102],[103,652],[167,0],[168,0]],
    [[38,678],[55,438],[96,872],[30,892],[32,831],[46,229],[9,90],[51,159],[117,582],[66,98],[39,244],[122,822],[168,0],[169,0]],
    [[22,847],[74,208],[35,235],[120,755],[124,837],[92,676],[14,110],[10,488],[81,251],[23,201],[100,606],[141,180],[169,0],[170,0]],
    [[133,477],[45,294],[114,589],[108,66],[52,787],[60,361],[61,679],[31,710],[82,673],[14,209],[97,233],[6,107],[170,0],[171,0]],
    [[18,319],[0,484],[75,127],[41,516],[138,646],[101,683],[77,137],[99,441],[33,319],[143,608],[73,220],[38,648],[171,0],[172,0]],
    [[51,388],[27,560],[29,28],[42,62],[59,623],[16,199],[20,662],[37,504],[138,533],[140,50],[142,670],[85,760],[172,0],[173,0]],
    [[76,842],[61,18],[31,10],[136,407],[104,425],[57,690],[142,496],[33,70],[129,837],[35,783],[124,588],[50,816],[173,0],[174,0]],
    [[103,186],[71,881],[138,814],[143,573],[38,342],[130,659],[109,802],[111,727],[43,590],[134,127],[61,821],[59,265],[174,0],[175,0]],
    [[11,350],[57,891],[65,710],[63,64],[139,706],[73,221],[119,733],[89,3],[46,249],[108,537],[51,789],[54,14],[175,0],[176,0]],
    [[139,47],[14,702],[67,513],[48,98],[108,423],[39,447],[76,463],[15,121],[53,102],[93,888],[132,210],[123,467],[176,0],[177,0]],
    [[53,63],[100,677],[5,447],[125,389],[91,141],[36,768],[75,390],[18,116],[60,167],[16,252],[106,209],[135,821],[177,0],[178,0]],
    [[8,665],[118,604],[105,192],[9,450],[28,104],[43,570],[50,767],[21,412],[56,207],[102,14],[69,381],[15,769],[178,0],[179,0]]
  ];
  const z=900;
  let count=0;
  const sets=rows.map(row=>{
    const length=row.length,edges=new Uint32Array(z*length);
    for(let j=0;j<length;j++){
      const [column,shift]=row[j];
      for(let i=0;i<z;i++)edges[i*length+j]=column*z+(i+shift)%z;
    }
    const start=count;count+=edges.length;
    return {edges,start,length};
  });
  const belief=new Int16Array(162000),messages=new Int16Array(count);
  const scratch=Array.from({length:4},()=>new Uint8Array(4050));

  // Layered normalized min-sum (3/4 gain). Compute both minima so each
  // outgoing message excludes its own observation, including tied minima.
  const extrinsic=new Int16Array(14);
  function step() {
    for (const {edges,start,length} of sets) {
      for (let i=0;i<edges.length;i+=length) {
        let first=32767, second=32767, at=-1, sign=0;
        for (let j=0;j<length;j++) {
          const value=belief[edges[i+j]]-messages[start+i+j];
          extrinsic[j]=value;
          sign^=value;
          const a=Math.abs(value);
          if (a<first) {
            second=first;
            first=a;
            at=j;
          } else if (a<second) second=a;
        }
        const m=Math.min(512,(3*first+2)>>2);
        const n=Math.min(512,(3*second+2)>>2);
        for (let j=0;j<length;j++) {
          const x=extrinsic[j], d=(sign^x)>>31, q=((at===j?n:m)^d)-d;
          messages[start+i+j]=q;
          belief[edges[i+j]]=x+q;
        }
      }
    }
  }

  function decode(sample,offset,stride,complete,iterations) {
    if (sample.length<offset+80999*stride+1) return;
    for (let i=0,p=offset;i<belief.length;i+=2,p+=stride) {
      // A missed stripe has no observation for either bit.
      if (sample[p]===256) {belief[i]=belief[i+1]=0;continue;}
      const center=130-sample[p];
      belief[i]=Math.max(-96,Math.min(96,center));
      belief[i+1]=Math.abs(center)-74;
    }
    let done=0;
    messages.fill(0);
    for (let it=0;it<=iterations && done!==15;it++) {
      if (it) step();
      for (let j=0;j<4;j++) {
        if (done&(1<<j)) continue;
        const a=scratch[j];
        for (let o=0,i=j*32400;o<4050;o++,i+=8) {
          a[o]=(belief[i]>>>31)<<7|(belief[i+1]>>>31)<<6|(belief[i+2]>>>31)<<5|(belief[i+3]>>>31)<<4|
               (belief[i+4]>>>31)<<3|(belief[i+5]>>>31)<<2|(belief[i+6]>>>31)<<1|(belief[i+7]>>>31);
        }
        // Zero padding can fill unused lanes. Never synthesize a valid row.
        if (!a[0] && a.every(x=>x===0)) {done|=1<<j;continue;}
        if (globalThis.veilGridRows.valid(a,8,0xffffffff,26)) {
          done|=1<<j;
          complete(a.slice(),j);
        }
      }
    }
    return done;
  }
  function clear() {
    belief.fill(0);
    messages.fill(0);
    extrinsic.fill(0);
    for (const row of scratch) row.fill(0);
  }
  return {decode,clear};
}

// Receiver-only compensation of a public 512-wide optical patch.
// The descriptor and all packet, vault, and record checks remain unchanged.
// Calibrate from adjacent luma samples, without a training image or page data.
function gridOpticalFit(pixels) {
  const W=512, H=162;
  if(pixels.length!==W*H*4)return pixels;
  // A last group can have long constant regions. Restrict estimation
  // to changing scan lines. Apply the result to all measured pixels.
  // Never substitute an assumed bit for a dark, missing or damaged row.
  const use=new Uint8Array(H);
  let sum=0,ss=0,count=0;
  for(let y=4;y<H-4;y++){
    let j=(y*W+4)*4+1;
    let u=0,v=0;
    for(let x=4;x<W-4;x++,j+=4){
      const s=pixels[j];u+=s;v+=s*s;
    }
    const mu=u/(W-8),variance=v/(W-8)-mu*mu;
    if(Math.abs(mu-130.45)>14 || variance<900)continue;
    use[y]=1;count+=W-8;sum+=u;ss+=v;
  }
  if(count<8*(W-8))return pixels;
  const mu=sum/count,variance=ss/count-mu*mu;
  if(!(variance>=16))return pixels;
  let sx=0,sy=0,nx=0,ny=0;
  for(let y=4;y<H-4;y++){
    if(!use[y])continue;
    let j=(y*W+4)*4+1;
    const join=use[y-1];
    for(let x=4;x<W-4;x++,j+=4){
      const u=pixels[j]-mu;
      if(x>4)sx+=u*(pixels[j-4]-mu);
      if(join)sy+=u*(pixels[j-W*4]-mu);
    }
    nx+=W-9;if(join)ny+=W-8;
  }
  function weight(product,pairs){
    const r=pairs?Math.min(.45,Math.max(0,product/(variance*pairs))):0;
    const a=r/(1+Math.sqrt(1-2*r*r));
    return a/(1-2*a);
  }
  const cx=weight(sx,nx),cy=weight(sy,ny);
  const tmp=new Float32Array(W*H);
  try{
    for(let i=0,j=1;i<tmp.length;i++,j+=4){
      const u=pixels[j],x=i&511;
      const a=x===0?u:pixels[j-4],b=x===511?u:pixels[j+4];
      tmp[i]=u-mu+cx*(2*u-a-b);
    }
    let m=0,v=0;
    for(let y=H-5;y>=4;y--){
      if(!use[y])continue;
      // Keep the adjacent rows intact until their last use.
      const row=y*W;
      for(let x=0;x<W;x++){
        const i=row+x,c=tmp[i],d=y===0?c:tmp[i-W];
        const e=y===H-1?c:tmp[i+W];
        const z=c+cy*(2*c-d-e);
        if(use[y]&&x>=4&&x<W-4){m+=z;v+=z*z;}
      }
    }
    const sd=Math.sqrt(Math.max(1,v/count-(m/count)**2));
    const gain=Math.min(2.3,Math.max(.75,83.3/sd));
    // Rows 0 and 1 are the public stamp. The green channel of the payload
    // is the only original input to the existing soft-decision decoder.
    for(let y=2;y<H;y++){
      const row=y*W;
      for(let i=row;i<row+W;i++){
        const c=tmp[i],a=tmp[i-W],b=y===H-1?c:tmp[i+W];
        const val=130.45+gain*(c+cy*(2*c-a-b));
        pixels[i*4+1]=Math.max(0,Math.min(255,Math.round(val)));
      }
    }
    return pixels;
  }finally{tmp.fill(0);use.fill(0);}
}

// Independent synthetic calibration for the 2160p -> 1440p resampling
// lattice. Nine phases of one fixed 5x5 neighborhood, no inference
// from page contents or other video. Always recheck the public stamp.
function gridOpticalPhase(rgba) {
  const weights=[
    [
      [-0.003161,-0.002063,-0.008434,0.000529,-0.005896,-0.001264,-0.003451,-0.046363,-0.009051,0.001332,-0.004126,-0.044442,0.962384,0.093283,-0.026546,-0.00438,-0.008836,0.087856,0.010031,-0.008858,0.000286,0.002922,-0.023812,-0.00547,0.003365],
      [-0.000023,-0.010943,-0.000689,-0.004222,-0.002997,0.003341,-0.030969,-0.037851,0.00891,-0.000646,-0.203249,0.692994,0.659487,-0.189336,0.013329,-0.021775,0.055894,0.070869,-0.027872,0.002561,0.008462,-0.021937,-0.018429,0.006099,-0.003817],
      [-0.005394,-0.000388,-0.008704,-0.001732,-0.004024,-0.00142,-0.009661,-0.045754,-0.002269,-0.000637,-0.025945,0.092629,0.960973,-0.039557,-0.00594,-0.011904,0.012538,0.089303,-0.005919,-0.001714,0.005606,-0.00783,-0.027145,0.001574,-0.003466]
    ],
    [
      [-0.006441,0.003699,-0.197709,-0.02529,0.002209,0.007397,-0.032882,0.674986,0.066492,-0.011689,-0.014757,-0.033934,0.675197,0.066039,-0.031812,0.006257,0.010231,-0.195762,-0.02193,0.011466,0.000411,-0.001334,0.014734,0.003604,-0.002013],
      [0.036724,-0.147653,-0.1331,0.035409,-0.008137,-0.132061,0.477786,0.470628,-0.139168,0.017873,-0.145627,0.471201,0.476248,-0.139743,0.001754,0.045297,-0.14288,-0.133853,0.03611,0.000629,-0.00246,0.009603,0.011059,-0.003081,-0.000044],
      [-0.003005,-0.018954,-0.197902,0.005406,-0.01201,-0.008104,0.056643,0.671205,-0.024459,0.017809,-0.035043,0.07431,0.677907,-0.034017,-0.025637,0.013928,-0.025998,-0.19862,0.010489,0.010531,-0.004171,0.004901,0.014022,-0.000579,-0.000039]
    ],
    [
      [0.000185,0.000695,-0.023323,-0.004051,0.002542,-0.000712,-0.009386,0.093266,0.009119,-0.002564,-0.002896,-0.044294,0.963899,0.095258,-0.026854,0.000188,0.001901,-0.038474,-0.003865,0.001275,0.000178,-0.000494,-0.003172,0.001156,-0.001731],
      [0.007074,-0.01481,-0.022186,0.007458,-0.003009,-0.025653,0.066751,0.064662,-0.021178,0.003818,-0.19782,0.685503,0.671252,-0.194191,0.015018,0.009479,-0.03081,-0.024153,0.006742,-0.00046,0.000756,-0.002554,-0.001499,0.00015,-0.000146],
      [-0.00149,-0.000956,-0.0279,0.002968,-0.002605,-0.0018,0.005515,0.095481,-0.005042,0.001829,-0.029232,0.097321,0.961265,-0.038054,-0.003507,0.001683,-0.003953,-0.038769,0.001276,0.000034,-0.001219,0.001244,-0.002825,-0.00001,0.000512]
    ]
  ];
  if (rgba.length!==683*216*4) throw Error('Invalid sample dimensions.');
  const out=new Uint8ClampedArray(512*162*4);
  const buffer=new Float64Array(687*220);
  try {
    for (let y=0;y<220;y++) {
      const base=683*Math.min(215,Math.max(0,y-2));
      for (let x=0;x<683;x++) buffer[687*y+x+2]=rgba[(base+x)*4+1]-130.45;
      buffer[687*y]=buffer[687*y+1]=buffer[687*y+2];
      buffer[687*y+685]=buffer[687*y+686]=buffer[687*y+684];
    }
    for (let y=0;y<162;y++) {
      const yp=687*Math.floor((2*y+1)*2/3);
      for (let x=0;x<512;x++) {
        const at=yp+Math.floor((2*x+1)*2/3),a=weights[y%3][x%3];
        let val=130.45;
        for (let i=0;i<5;i++) {
          const p=at+i*687,j=i*5;
          val+=a[j]*buffer[p]+a[j+1]*buffer[p+1]+a[j+2]*buffer[p+2]+
            a[j+3]*buffer[p+3]+a[j+4]*buffer[p+4];
        }
        out[(512*y+x)*4+1]=Math.round(val);
      }
    }
    return out;
  } finally { buffer.fill(0); }
}
