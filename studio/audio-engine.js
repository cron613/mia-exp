/* MIA perception audio engine. Web Audio, no servers or external dependencies. */
'use strict';
const MC = window.MiaCore = {};
MC.copy = x => JSON.parse(JSON.stringify(x));
MC.clamp = (x,a,b) => Math.max(a,Math.min(b,x));
MC.curve = (points,x) => {
  if(x<=points[0][0]) return points[0][1];
  for(let i=1;i<points.length;i++) if(x<=points[i][0]) {
    const [a,b]=[points[i-1],points[i]], f=(x-a[0])/(b[0]-a[0]); return a[1]+f*(b[1]-a[1]);
  }
  return points.at(-1)[1];
};
MC.rng = seed => {let s=seed>>>0||1707;return()=>{s^=s<<13;s^=s>>>17;s^=s<<5;return(s>>>0)/4294967296;};};
MC.validate = (bank,cues) => {
  if(bank.schema!==1||bank.kind!=='mia_event_bank'||!bank.events||!bank.parameters) throw Error('MIA 이벤트 뱅크 형식이 아닙니다.');
  const numeric=(v,a,b,label)=>{if(typeof v!=='number'||!Number.isFinite(v)||v<a||v>b)throw Error(label+' 범위: '+a+' ~ '+b);};
  for(const [name,p] of Object.entries(bank.parameters)){numeric(p.min,-100000,100000,name);numeric(p.max,p.min+.000001,100000,name);numeric(p.default,p.min,p.max,name);}
  for(const [name,g]of Object.entries(bank.mixer?.bus_gains||{}))numeric(g,0,1,'버스 '+name);
  for(const [name,e] of Object.entries(bank.events)) {
    numeric(e.duration,.05,600,name+' 길이');if(!Array.isArray(e.clips)||e.clips.length>512)throw Error('클립 수를 확인하세요.');
    const ids=new Set();for(const c of e.clips){if(ids.has(c.id))throw Error('클립 ID 중복');ids.add(c.id);
      numeric(c.at,0,e.duration,'시작');numeric(c.duration,.02,e.duration-c.at+.00001,'길이');
      for(const k of c.choices||[c.cue])if(!cues[k])throw Error('없는 CUE: '+k);
      numeric(c.gain??.5,0,1,'게인');numeric(c.pan??0,-1,1,'좌우');numeric(c.probability??1,0,1,'확률');numeric(c.jitter??0,0,2,'시각 변형');
      numeric(c.source_start??0,0,600,'원본 위치');numeric(c.attack??.03,0,20,'진입');numeric(c.release??.15,0,20,'퇴장');
      for(const [prop,a] of Object.entries(c.automation||{})) {
        if(!['gain','pan','cutoff','distance'].includes(prop)||!bank.parameters[a.parameter]||!Array.isArray(a.points)||a.points.length<2)throw Error('자동화 형식 확인');
        let prev=-Infinity;for(const p of a.points){const spec=bank.parameters[a.parameter];numeric(p[0],spec.min,spec.max,'곡선 x');if(p[0]<=prev)throw Error('곡선 x는 증가해야 합니다.');prev=p[0];
          const lim={gain:[0,1],pan:[-1,1],cutoff:[80,20000],distance:[0,100]}[prop];numeric(p[1],...lim,'곡선 y');}
      }
    }
  }
  return true;
};
MC.controls=(clip,params,position)=>{
  let gain=clip.gain??.5,pan=clip.pan??0,cutoff=20000,distance=0;
  for(const [prop,a]of Object.entries(clip.automation||{})){
    const x=a.parameter==='Timeline'?position:params[a.parameter],v=MC.curve(a.points,x);
    if(prop==='gain')gain*=v;else if(prop==='pan')pan=v;else if(prop==='cutoff')cutoff=v;else distance=v;
  }
  return {gain:MC.clamp(gain/(1+.22*distance),0,1),pan:MC.clamp(pan,-1,1),cutoff:MC.clamp(cutoff,80,20000),distance};
};
MC.impulse=ctx=>{const n=Math.floor(ctx.sampleRate*2.3),b=ctx.createBuffer(2,n,ctx.sampleRate),r=MC.rng(47);
  for(let ch=0;ch<2;ch++){const x=b.getChannelData(ch);let low=0;for(let i=0;i<n;i++){low=.62*low+.38*(r()*2-1);x[i]=low*Math.exp(-6.9*i/n)*.3;}x[0]=0;}return b;};
MC.graph=ctx=>{
  const master=ctx.createGain(),inputMeter=ctx.createAnalyser(),compressor=ctx.createDynamicsCompressor(),ceiling=ctx.createWaveShaper(),meter=ctx.createAnalyser();
  master.gain.value=.8;inputMeter.fftSize=meter.fftSize=2048;compressor.threshold.value=-2;compressor.knee.value=1;compressor.ratio.value=20;compressor.attack.value=.003;compressor.release.value=.12;
  const shape=new Float32Array(4096);for(let i=0;i<shape.length;i++){const x=i/(shape.length-1)*2-1,a=Math.abs(x);shape[i]=Math.sign(x)*(a<=.8?a:.8+.18*Math.tanh((a-.8)/.18));}ceiling.curve=shape;ceiling.oversample='4x';
  master.connect(inputMeter);inputMeter.connect(compressor);compressor.connect(ceiling);ceiling.connect(meter);meter.connect(ctx.destination);
  const world=ctx.createGain();world.gain.value=1;world.connect(master);
  const reverb=ctx.createConvolver(),wet=ctx.createGain();reverb.buffer=MC.impulse(ctx);wet.gain.value=.17;reverb.connect(wet);wet.connect(master);
  const buses={};for(const name of ['music','ambience','foley','sfx','bell','voice','ui','preview']){
    const gain=ctx.createGain(),lowpass=ctx.createBiquadFilter(),analyser=ctx.createAnalyser(),send=ctx.createGain();
    gain.gain.value=1;lowpass.type='lowpass';lowpass.frequency.value=Math.min(20000,ctx.sampleRate*.45);lowpass.Q.value=.5;analyser.fftSize=1024;
    gain.connect(lowpass);lowpass.connect(analyser);analyser.connect(['ambience','foley','sfx','bell'].includes(name)?world:master);
    send.gain.value={bell:.18,foley:.08,sfx:.05,ambience:.04}[name]||0;lowpass.connect(send);send.connect(reverb);
    buses[name]={gain,lowpass,analyser,send,userGain:1,mute:false,solo:false,lastGain:1};
  }
  return {master,world,buses,meter,inputMeter,compressor,wet};
};
MC.voice=(ctx,graph,buffer,clip,when,length,offset=0)=>{
  const source=ctx.createBufferSource(),lp=ctx.createBiquadFilter(),pan=ctx.createStereoPanner(),mod=ctx.createGain(),env=ctx.createGain();
  source.buffer=buffer;source.loop=!!clip.loop;source.loopStart=Math.min(clip.source_start||0,buffer.duration-.001);source.loopEnd=buffer.duration;
  lp.type='lowpass';lp.Q.value=.5;lp.frequency.value=Math.min(20000,ctx.sampleRate*.45);
  source.connect(lp);lp.connect(pan);pan.connect(mod);mod.connect(env);env.connect(graph.buses[clip.bus].gain);
  const attack=Math.min(clip.attack??.03,length/2),release=Math.min(clip.release??.15,length/2);
  env.gain.setValueAtTime(attack?0:1,when);if(attack)env.gain.linearRampToValueAtTime(1,when+attack);
  env.gain.setValueAtTime(1,when+Math.max(attack,length-release));env.gain.linearRampToValueAtTime(0,when+length);
  const off=clip.loop?offset%buffer.duration:Math.min(offset,buffer.duration-.0001);
  source.start(when,Math.max(0,off));source.stop(when+length+.001);
  return {source,lp,pan,mod,env,when,end:when+length,nodes:[source,lp,pan,mod,env]};
};
MC.wav = buffer=>{
  const n=buffer.length,c=buffer.numberOfChannels,ab=new ArrayBuffer(44+n*c*2),v=new DataView(ab);let o=0;
  const s=t=>{for(const x of t)v.setUint8(o++,x.charCodeAt(0));},u32=x=>{v.setUint32(o,x,true);o+=4;},u16=x=>{v.setUint16(o,x,true);o+=2;};
  s('RIFF');u32(36+n*c*2);s('WAVEfmt ');u32(16);u16(1);u16(c);u32(buffer.sampleRate);u32(buffer.sampleRate*c*2);u16(c*2);u16(16);s('data');u32(n*c*2);
  let peak=0;const channels=Array.from({length:c},(_,i)=>buffer.getChannelData(i));
  for(let i=0;i<n;i++)for(let j=0;j<c;j++){let x=channels[j][i];peak=Math.max(peak,Math.abs(x));x=MC.clamp(x,-1,1);v.setInt16(o,x<0?x*32768:x*32767,true);o+=2;}
  return {blob:new Blob([ab],{type:'audio/wav'}),bytes:ab,peak};
};
class MiaAudio {
  constructor(bank,cues,logger=()=>{}){this.bank=bank;this.cues=cues;this.log=logger;this.files=[];this.buffers=new Map();this.pendingBuffers=new Map();this.bytes=0;this.ctx=null;this.graph=null;this.instances=new Map();this.serial=0;this.voices=new Set();this.params=Object.fromEntries(Object.entries(bank.parameters).map(([k,p])=>[k,p.default]));this.targets={...this.params};this.snaps={};this.last=0;this.frame=null;this.timer=null;this.plan=null;}
  async init(){if(!this.ctx){this.ctx=new (window.AudioContext||window.webkitAudioContext)();this.graph=MC.graph(this.ctx);for(const [name,g]of Object.entries(this.bank.mixer?.bus_gains||{}))if(this.graph.buses[name])this.graph.buses[name].userGain=g;this.last=this.ctx.currentTime;this.timer=setInterval(()=>this.schedule(),25);this.animate();}if(this.ctx.state!=='running')await this.ctx.resume();}
  async importFolder(files,{readBank=true}={}){this.stopAll();this.files=Array.from(files);this.buffers.clear();this.pendingBuffers.clear();this.bytes=0;
    const read=async name=>{const f=this.files.find(f=>(f.webkitRelativePath||f.name).endsWith('/audio/'+name));return f?JSON.parse(await f.text()):null;};
    const cues=await read('cues.json');if(cues?.cues)this.cues=cues.cues;
    const bank=readBank?await read('events.json'):null;if(bank){MC.validate(bank,this.cues);this.bank=bank;this.params=Object.fromEntries(Object.entries(bank.parameters).map(([k,p])=>[k,p.default]));this.targets={...this.params};}
    if(this.graph)for(const [name,g]of Object.entries(this.bank.mixer?.bus_gains||{}))if(this.graph.buses[name])this.graph.buses[name].userGain=g;
    this.log('폴더 연결 · '+this.files.length+'개 파일');return this.bank;
  }
  findFile(path){const matches=this.files.filter(f=>{const p=(f.webkitRelativePath||f.name).replaceAll('\\','/');return p===path||p.endsWith('/'+path);});if(matches.length>1)throw Error('중복 경로: '+path);return matches[0];}
  async buffer(cueId){await this.init();const d=this.cues[cueId];if(!d)throw Error('없는 CUE '+cueId);const path=[...d.files,...(d.fallback||[])].find(p=>this.findFile(p));if(!path)throw Error('음원 없음: '+cueId+' · 먼저 game 폴더를 연결하세요.');
    if(!this.buffers.has(path)){if(!this.pendingBuffers.has(path))this.pendingBuffers.set(path,(async()=>{const f=this.findFile(path),b=await this.ctx.decodeAudioData(await f.arrayBuffer());this.buffers.set(path,b);this.bytes+=b.length*b.numberOfChannels*4;return b;})());try{await this.pendingBuffers.get(path);}finally{this.pendingBuffers.delete(path);}}return this.buffers.get(path);
  }
  async preload(event){const ids=new Set(event.clips.flatMap(c=>c.choices||[c.cue]));await Promise.all([...ids].map(async k=>{const b=await this.buffer(k);return b;}));}
  async play(name,{replace=true,seed=1707}={}){await this.init();const e=this.bank.events[name];if(!e)throw Error('없는 이벤트');await this.preload(e);if(replace)this.stopAll();
    const same=[...this.instances.values()].filter(i=>i.name===name);if(same.length>=(e.max_instances||1))this.stop(same[0].id,0);
    const i={id:++this.serial,name,event:MC.copy(e),start:this.ctx.currentTime+.06,scheduled:new Set(),cycles:new Map(),seed};this.instances.set(i.id,i);for(const s of e.snapshots||[])this.snapshot(s,1,i.id);this.log('START '+name);return i.id;}
  schedule(){if(!this.ctx||this.ctx.state!=='running')return;const now=this.ctx.currentTime,horizon=now+.15;
    for(const i of [...this.instances.values()]){const elapsed=now-i.start,e=i.event;if(elapsed>=e.duration&&!e.loop){this.stop(i.id);continue;}
      const cycle=Math.max(0,Math.floor(Math.max(0,elapsed)/e.duration)),last=e.loop?Math.floor(Math.max(0,horizon-i.start)/e.duration):0;
      for(let cyc=cycle;cyc<=last;cyc++){
        if(!i.cycles.has(cyc)){const r=MC.rng(i.seed+cyc*7919);i.cycles.set(cyc,e.clips.map(c=>({clip:c,unit:r()*2-1,roll:r(),choice:r()})));}
        for(const item of i.cycles.get(cyc)){const c=item.clip,key=cyc+':'+c.id,jitter=(c.jitter||0)*(c.jitter_parameter?this.params[c.jitter_parameter]:1),when=i.start+cyc*e.duration+MC.clamp(c.at+item.unit*jitter,0,e.duration-c.duration),end=when+c.duration;
          if(i.scheduled.has(key)||when>horizon||end<=now)continue;i.scheduled.add(key);
          if(item.roll>=(c.probability??1)){this.log('OMIT '+c.id);continue;}
          if(c.condition){const x=this.params[c.condition.parameter];if(x<(c.condition.min??-Infinity)||x>(c.condition.max??Infinity))continue;}
          if(this.voices.size>=64){this.log('VOICE BUDGET · 64');continue;}
          const choices=c.choices||[c.cue],cid=choices[Math.floor(item.choice*choices.length)],d=this.cues[cid];const path=[...d.files,...(d.fallback||[])].find(p=>this.buffers.has(p)),b=this.buffers.get(path);if(!b)continue;
          const actual=Math.max(when,now+.004),late=actual-when,clip={...c,bus:c.bus||d.bus};
          if(actual>=end)continue;
          const v=MC.voice(this.ctx,this.graph,b,clip,actual,end-actual,(c.source_start||0)+late);Object.assign(v,{clip,cid,instance:i.id,origin:i.start+cyc*e.duration,stop:false});
          this.voices.add(v);v.source.onended=()=>{this.voices.delete(v);for(const n of v.nodes)try{n.disconnect();}catch{}};
          const controls=MC.controls(c,this.params,actual-v.origin);controls.cutoff=Math.min(controls.cutoff,this.ctx.sampleRate*.45);
          v.mod.gain.setValueAtTime(controls.gain,actual);v.pan.pan.setValueAtTime(controls.pan,actual);v.lp.frequency.setValueAtTime(controls.cutoff,actual);v.lastControls=controls;
        }
      }
      for(const key of [...i.cycles.keys()])if(key<cycle-1){i.cycles.delete(key);for(const s of [...i.scheduled])if(s.startsWith(key+':'))i.scheduled.delete(s);}
    }
  }
  stop(id,release=null){const i=this.instances.get(id);if(!i)return;const now=this.ctx.currentTime,r=release??i.event.release??.4;this.instances.delete(id);
    for(const v of this.voices)if(v.instance===id&&!v.stop){v.stop=true;const p=v.env.gain;if(p.cancelAndHoldAtTime)p.cancelAndHoldAtTime(now);else{p.cancelScheduledValues(now);p.setValueAtTime(1,now);}p.linearRampToValueAtTime(0,now+r);try{v.source.stop(now+r+.005);}catch{}}
    for(const s of Object.values(this.snaps))delete s.owners[id];this.log('STOP '+i.name);}
  stopAll(){for(const i of [...this.instances.values()])this.stop(i.id,0);this.plan=null;this.snaps={};}
  async pause(){if(!this.ctx)return;if(this.ctx.state==='running')await this.ctx.suspend();else await this.ctx.resume();}
  parameter(name,value){const p=this.bank.parameters[name];if(!p||p.readonly)return;this.targets[name]=MC.clamp(Number(value),p.min,p.max);}
  recipe(name){const r=this.bank.recipes[name];if(!r)return;for(const [p,v]of Object.entries(r))this.parameter(p,v);this.snapshot('suspended',name==='suspended'?1:0);this.log('STATE '+name);}
  snapshot(name,weight,owner='manual'){if(!this.bank.snapshots[name])return;const s=this.snaps[name]??={value:0,owners:{}};if(weight)s.owners[owner]=weight;else delete s.owners[owner];}
  async arc(){this.params={...this.params,...this.bank.recipes.calm};this.targets={...this.params};const id=await this.play('perception.arc');this.recipe('calm');this.plan={start:this.instances.get(id).start,steps:[[12,'doubt'],[26,'approach'],[43,'suspended'],[51,'release']],fired:new Set()};return id;}
  seek(id,position){const i=this.instances.get(id);if(!i)return;const event=i.name;this.stop(id,0);this.play(event).then(key=>{const n=this.instances.get(key);n.start=this.ctx.currentTime-MC.clamp(position,0,n.event.duration-.01);});}
  animate(){this.frame=requestAnimationFrame(()=>this.animate());if(!this.ctx)return;const now=this.ctx.currentTime,dt=Math.min(.2,Math.max(0,now-this.last));this.last=now;if(this.ctx.state!=='running')return;
    if(this.plan){for(const [at,state]of this.plan.steps)if(now-this.plan.start>=at&&!this.plan.fired.has(at)){this.plan.fired.add(at);this.recipe(state);}}
    for(const [name,target]of Object.entries(this.targets)){const p=this.bank.parameters[name],alpha=p.smooth?1-Math.exp(-dt/p.smooth):1;this.params[name]+=(target-this.params[name])*alpha;}
    for(const v of this.voices){
      if(v.stop||now<v.when)continue;
      const x=MC.controls(v.clip,this.params,now-v.origin), last=v.lastControls;
      x.cutoff=Math.min(x.cutoff,this.ctx.sampleRate*.45);
      if(x.gain!==last.gain)v.mod.gain.setTargetAtTime(x.gain,now,.035);
      if(x.pan!==last.pan)v.pan.pan.setTargetAtTime(x.pan,now,.035);
      if(x.cutoff!==last.cutoff)v.lp.frequency.setTargetAtTime(x.cutoff,now,.035);
      v.lastControls=x;
    }
    const snapshot=Object.fromEntries(Object.keys(this.graph.buses).map(k=>[k,1]));for(const [name,s]of Object.entries(this.snaps)){const d=this.bank.snapshots[name],target=Math.max(0,...Object.values(s.owners)),dur=target>s.value?d.attack:d.release;s.value+=MC.clamp(target-s.value,-dt/(dur||.001),dt/(dur||.001));for(const [bus,g]of Object.entries(d.buses||{}))snapshot[bus]*=1+(g-1)*s.value;if(!Object.keys(s.owners).length&&s.value<1e-5)delete this.snaps[name];}
    const solo=Object.values(this.graph.buses).some(b=>b.solo);for(const [name,b]of Object.entries(this.graph.buses)){let gain=(b.mute||(solo&&!b.solo))?0:b.userGain*snapshot[name];if(gain!==b.lastGain){b.gain.gain.setTargetAtTime(gain,now,.04);b.lastGain=gain;}}
  }
  meters(){if(!this.graph)return{};const read=a=>{const data=new Float32Array(a.fftSize);a.getFloatTimeDomainData(data);let peak=0,sum=0;for(const x of data){peak=Math.max(peak,Math.abs(x));sum+=x*x;}return {peak,db:20*Math.log10(Math.max(1e-7,peak)),rms:Math.sqrt(sum/data.length)};};return {master:read(this.graph.meter),input:read(this.graph.inputMeter),buses:Object.fromEntries(Object.entries(this.graph.buses).map(([k,b])=>[k,read(b.analyser)]))};}
  async render(name,{duration=null,arc=false}={}){const e=this.bank.events[name];await this.preload(e);const length=MC.clamp(duration??e.duration,1,180),ctx=new OfflineAudioContext(2,Math.ceil((length+2.5)*32000),32000),graph=MC.graph(ctx),base={...this.targets};
    const valuesAt=t=>{if(!arc)return base;const steps=[[0,'calm'],[12,'doubt'],[26,'approach'],[43,'suspended'],[51,'release']],state={...base,...this.bank.recipes.calm};
      for(let j=0;j<steps.length&&steps[j][0]<=t;j++){const [at,key]=steps[j],until=Math.min(t,steps[j+1]?.[0]??t),target=this.bank.recipes[key];for(const [p,v]of Object.entries(target)){const tau=this.bank.parameters[p].smooth||0;state[p]=tau?state[p]+(v-state[p])*(1-Math.exp(-(until-at)/tau)):v;}}return state;};
    for(let cycle=0;cycle<Math.ceil(length/e.duration);cycle++){
      if(cycle&&!e.loop)break;const rng=MC.rng(1707+cycle*7919);
      for(const c of e.clips){const at=cycle*e.duration+MC.clamp(c.at+(rng()*2-1)*(c.jitter||0)*(c.jitter_parameter?valuesAt(cycle*e.duration+c.at)[c.jitter_parameter]:1),0,e.duration-c.duration),roll=rng(),choice=rng();if(at>=length||roll>=(c.probability??1))continue;
        const params=valuesAt(at);if(c.condition&&(params[c.condition.parameter]<(c.condition.min??-Infinity)||params[c.condition.parameter]>(c.condition.max??Infinity)))continue;
        const choices=c.choices||[c.cue],cid=choices[Math.floor(choice*choices.length)],b=await this.buffer(cid),d=this.cues[cid],clip={...c,bus:c.bus||d.bus};const len=Math.min(c.duration,length-at),v=MC.voice(ctx,graph,b,clip,at,len,c.source_start||0);
        for(let t=at;t<=at+len+.0001;t+=.05){const x=MC.controls(c,valuesAt(t),t-cycle*e.duration);v.mod.gain.linearRampToValueAtTime(x.gain,t);v.pan.pan.linearRampToValueAtTime(x.pan,t);v.lp.frequency.linearRampToValueAtTime(Math.min(x.cutoff,14400),t);}
      }
    }
    const solo=this.graph&&Object.values(this.graph.buses).some(b=>b.solo);
    for(const [name,b]of Object.entries(graph.buses)){const live=this.graph?.buses[name],g=(live?.mute||(solo&&!live?.solo))?0:live?.userGain??1;
      for(let t=0;t<=length;t+=.05){let value=g;const names=new Set([...(e.snapshots||[]),...Object.keys(this.snaps),...(arc?['suspended']:[])]);
        for(const snap of names){const s=this.bank.snapshots[snap];if(!s)continue;let weight=0;if((e.snapshots||[]).includes(snap))weight=s.attack?Math.min(1,t/s.attack):1;
          if(arc&&snap==='suspended')weight=t<43?0:t<51?Math.min(1,(t-43)/s.attack):Math.max(0,1-(t-51)/s.release);
          else if(!arc)weight=Math.max(weight,Math.max(0,...Object.values(this.snaps[snap]?.owners||{})));
          value*=1+((s.buses[name]??1)-1)*weight;}
        b.gain.gain.linearRampToValueAtTime(value,t);
      }
    }
    // The arc's scripted quiet interval lives in its clips; no inferred emotional data.
    const buffer=await ctx.startRendering();const result=MC.wav(buffer);result.buffer=buffer;return result;
  }
}
window.MiaAudio=MiaAudio;
