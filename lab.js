// Keep the demo, manual uploads and the original traffic generator mutually exclusive.
let job, previous, incident=false, streak=0;
const put=(id,value)=>el(id).textContent=value;
const mean=a=>a.reduce((s,n)=>s+n,0)/a.length;
function item(tag,text,style=''){
  const node=document.createElement(tag);
  node.className=style;
  node.textContent=text;
  return node;
}
el('theme').onclick=()=>{
  const dark=document.body.classList.toggle('dark');
  put('theme',dark?'Light mode':'Dark mode');
};
function eventLog(message,bad=false){
  const list=el('events');
  if(!list.dataset.active) list.replaceChildren();
  list.dataset.active='1';
  list.prepend(item('li',new Date().toTimeString().slice(0,8)+'  '+message,bad?'bad':''));
  if(list.children.length>50) list.lastChild.remove();
}
function download(name,data){
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  a.download='hearsafe-'+name+'.json';
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
el('json').onclick=()=>download('history',historyRows.map(([time,sample,http,result,ms,id])=>
  ({time,sample,http,result,ms,id})));
function resetDetails(){
  el('copyId').onclick=null;
  el('retry').onclick=null;
  put('payload','');
}
el('closeDetail').onclick=()=>el('detail').close();
el('detail').onclose=resetDetails;
function attachDetails(row,input,data,passed){
  const button=item('button','Inspect');
  row.insertCell().append(button);
  button.onclick=()=>{
    const id=data?.request_id;
    el('copyId').hidden=!id;
    put('copyId','Copy request ID');
    el('copyId').onclick=async()=>{
      try{
        await navigator.clipboard.writeText(id);
        put('copyId','Copied');
      }catch{put('copyId',id)}
    };
    put('payload',JSON.stringify(data??{error:row.cells[3].textContent},null,2));
    el('retry').onclick=()=>{el('detail').close();send(input)};
    el('detail').showModal();
  };
  const ok=row.cells[2].textContent==='200';
  if(!ok || !passed){
    incident=true;
    streak=0;
    eventLog(row.cells[2].textContent+' · '+input.name+(passed?' · expected rejection':' · unexpected'),true);
  }else if(incident && ++streak>=3){
    incident=false;
    eventLog('Traffic recovered · three consecutive HTTP 200 responses');
  }
  traceResponse(data?Number(row.cells[2].textContent):null,data?.request_id||'No ID',row.cells[4].textContent);
}
el('traceOk').onclick=()=>send(sample('tone',true));
el('traceBad').onclick=()=>send(sample('invalid'));
document.addEventListener('click',event=>{
  if(!el('tools').contains(event.target)||event.target.closest('a'))el('tools').open=false;
});
document.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&el('tools').open){
    el('tools').open=false;
    el('tools').querySelector('summary').focus();
  }
});
let baseline;
const series=[];
async function refresh(){
  try{
    const response=await fetch('/activity',{cache:'no-store',signal:AbortSignal.timeout(3000)});
    const {statuses,times,uptime}=await response.json();
    const total=Object.values(statuses).reduce((a,b)=>a+b,0);
    const now=performance.now();
    if(!baseline || total<baseline.total || uptime<baseline.uptime || now-baseline.now>5000){
      baseline={total,now,uptime};
      series.length=0;
    }
    const rate=(total-baseline.total)*1000/Math.max(1,now-baseline.now);
    baseline={total,now,uptime};
    series.push({now,rate});
    while(series[0].now<now-60000)series.shift();
    const max=Math.max(1,...series.map(s=>s.rate));
    el('quiet').hidden=series.some(s=>s.rate>0);
    put('quiet',series.length===1?'Collecting samples…':'No uploads in the observed interval');
    el('line').setAttribute('d',series.map((s,i)=>(i?'L':'M')+(300-(now-s.now)/200)+' '+(80-73*s.rate/max)).join(' '));
    put('live',rate.toFixed(1)+' req/s');
    put('codes',Object.entries(statuses).map(([k,v])=>'HTTP '+k+' × '+v).join('  ·  ')||'No uploads yet');
    times.sort((a,b)=>a-b);
    const countClass=digit=>Object.entries(statuses).reduce((n,[code,count])=>
      n+(code.startsWith(digit)?count:0),0);
    put('uptime','Up '+Math.floor(uptime/60)+'m '+uptime%60+'s');
    const values={'Total':total,'Accepted':countClass('2'),'Rejected · 4xx':countClass('4'),
      'Server errors · 5xx':countClass('5'),'Mean':times.length?mean(times).toFixed(1)+' ms':'—',
      'P95':times.length?times[Math.ceil(.95*times.length)-1]+' ms':'—'};
    el('kpis').replaceChildren(...Object.entries(values).map(([key,value])=>{
      const cell=item('div','');
      cell.append(item('small',key),item('b',value));
      return cell;
    }));
  }catch{
    baseline=null;
    put('uptime','');
    el('quiet').hidden=true;
    put('live','Offline');
    put('codes','Activity unavailable');
    el('line').removeAttribute('d');
    el('kpis').replaceChildren();
  }finally{setTimeout(refresh,1000)}
}
let checkTimer;
const serviceNames=document.querySelector('[data-monitor][hidden]')?['FastAPI']:
  ['FastAPI','Prometheus','Grafana','Loki','Alloy'];
function badges(state,message){
  el('services').replaceChildren(...serviceNames.map(name=>{
    if(state[name]===true)return item('small','● '+name+' ready','good');
    if(state[name]===false)return item('small','× '+name+' unavailable','bad');
    return item('small','○ '+name+' '+message);
  }));
}
async function services(){
  if(el('recheck').disabled)return;
  clearTimeout(checkTimer);
  el('recheck').disabled=true;
  badges({},'checking…');
  put('checked','Running checks…');
  const start=performance.now();
  try{
    const response=await fetch('/services',{cache:'no-store',signal:AbortSignal.timeout(4000)});
    if(!response.ok) throw Error();
    const state=await response.json();
    badges(state,'unknown');
    put('checked','Checked '+new Date().toLocaleTimeString()+' · '+Math.round(performance.now()-start)+' ms');
  }catch{
    badges({},'unknown');
    put('checked','Check failed at '+new Date().toLocaleTimeString());
  }finally{
    el('recheck').disabled=false;
    checkTimer=setTimeout(services,10000);
  }
}
el('recheck').onclick=services;
document.addEventListener('visibilitychange',()=>{if(!document.hidden)services()});
window.addEventListener('online',services);
window.addEventListener('offline',()=>{badges({},'unknown');put('checked','Offline')});
refresh();
services();

const repeat=(type,n)=>Array(n).fill(type);
const valid=()=>choose(['tone','stereo','silence','clipping']);
const scenarios={
  'Normal traffic':['Ten varied recordings at one-second intervals.',()=>Array.from({length:10},valid)],
  'Rush hour':['24 rapid requests, one at a time.',()=>repeat('tone',24),100],
  'Corrupted files':['Five malformed WAV headers should return 422.',()=>repeat('invalid',5)],
  'Oversized upload':['One byte over 8 MiB should return 413.',()=>['oversize']],
  'Silent audio':['Check for digital silence and null RMS.',()=>repeat('silence',3)],
  'Audio clipping':['Detect full-scale samples in three recordings.',()=>repeat('clipping',3)],
  'Slow response':['Add 800 ms on the server for each of six requests.',()=>repeat('slow',6)],
  'Error spike':['Two valid uploads followed by eight intentional client errors.',()=>['tone','tone',...repeat('invalid',8)],350],
  'Recovery':['Three rejections followed by six valid recordings. Look for recovery after three successes.',()=>[...repeat('invalid',3),...repeat('tone',6)]],
  'Random day':['Twenty randomized audio and validation cases.',()=>Array.from({length:20},()=>choose([valid(),valid(),'invalid','wrong','slow'])),500],
  'Concurrent users':['Four waves of three simultaneous uploads.',()=>Array.from({length:12},valid),1000,3],
  'Wrong format':['Send plain text in place of a WAV file.',()=>['wrong']]
};
for(const title of Object.keys(scenarios)) el('scenario').add(new Option(title,title));
el('scenario').onchange=()=>put('scenarioInfo',scenarios[el('scenario').value][0]);
el('scenario').onchange();

function synthetic(type){
  switch(type){
    case 'oversize':return {file:new Blob([new Uint8Array(8388609)]),name:'Oversized',expected:413,oversize:true};
    case 'empty':return {file:new Blob(),name:'Empty body',expected:422};
    case 'wrong':return {file:new Blob(['Hello'],{type:'text/plain'}),name:'Plain text',expected:422};
    case 'stereo':return sample('tone',false,true);
    case 'slow':return {...sample('tone'),slow:true};
    default:return sample(type);
  }
}
async function check(type){
  if(!['health','metrics','services'].includes(type)){
    const response=await send(synthetic(type));
    if(type==='slow' && response.ms<790) response.passed=false;
    return {type,...response};
  }
  const start=performance.now();
  try{
    const r=await fetch('/'+type,{signal:AbortSignal.any([job.signal,AbortSignal.timeout(5000)])});
    const data=type==='metrics'?await r.text():await r.json();
    const valid=type==='health'?data.status==='ok':type==='services'?data.FastAPI&&Object.values(data).every(Boolean):
      data.includes('hearsafe_analysis_seconds_bucket')&&data.includes('hearsafe_requests_total');
    return {type,status:r.status,passed:r.ok&&valid,ms:Math.round(performance.now()-start),
      services:type==='services'?data:undefined};
  }catch{return {type,passed:false,status:'Unavailable',ms:Math.round(performance.now()-start)}}
}
function pause(ms){
  return new Promise(resolve=>{
    const timer=setTimeout(done,ms);
    function done(){
      clearTimeout(timer);
      job.signal.removeEventListener('abort',done);
      resolve();
    }
    job.signal.addEventListener('abort',done);
  });
}
async function run(title,steps,delay=1000,width=1){
  if(job||busy||running) return;
  job=new AbortController();
  controls();
  const results=[];
  const panel=el('session');
  panel.hidden=false;
  put('jobTitle',title);
  put('compare','');
  el('checks').replaceChildren();
  el('report').disabled=true;
  el('done').max=steps.length;
  el('done').value=0;
  eventLog(title+' started');
  panel.scrollIntoView({block:'center'});
  let state='Completed';
  try{
    for(let i=0;i<steps.length&&!job.signal.aborted;i+=width){
      const batch=steps.slice(i,i+width);
      const label=batch[0].label||batch.map(s=>s.type).join(' + ');
      put('jobState',(i+1)+' / '+steps.length+' · '+label);
      const responses=await Promise.all(batch.map(s=>check(s.type)));
      if(job.signal.aborted) break;
      for(const r of responses){
        results.push(r);
        el('checks').prepend(item('li',(r.passed?'✓ ':'✕ ')+r.type+' · '+r.status+' · '+r.ms+' ms'+(r.id?' · '+r.id:''),r.passed?'good':'bad'));
      }
      el('done').value=results.length;
      const rejected=results.filter(r=>r.status>=400).length;
      put('compare',rejected+' rejected / '+results.length+' checks · '+Math.round(100*rejected/results.length)+'%');
      if(i+width<steps.length) await pause(delay);
    }
    if(job.signal.aborted) state='Stopped';
  }catch{state='Interrupted'}
  finally{
    job=null;
    controls();
  }
  const passed=results.filter(r=>r.passed).length;
  const summary=passed+'/'+steps.length+' passed'+(results.length?' · '+mean(results.map(r=>r.ms)).toFixed(1)+' ms mean':'');
  put('jobState',state+' · '+summary);
  put('compare',previous?'Previous · '+previous:'Run another scenario to compare results.');
  previous=title+' · '+summary;
  eventLog(title+' · '+state+' · '+summary,passed!==steps.length);
  el('report').onclick=()=>download('report',{title,state,planned:steps.length,passed,results});
  el('report').disabled=false;
}
el('stop').onclick=()=>job?.abort();
el('launch').onclick=()=>{
  const title=el('scenario').value;
  const [,plan,delay,width]=scenarios[title];
  run(title,plan().map(type=>({type})),delay,width);
};
el('suite').onclick=()=>run('API checks',
  ['health','tone','invalid','oversize','empty','stereo','silence','clipping','wrong','metrics'].map(type=>({type})),150);
el('guide').onclick=()=>run('Guided demo',[
  {type:'health',label:'Check the decoder with a known signal.'},
  {type:'tone',label:'Measure a valid WAV and inspect the waveform below.'},
  ...Array.from({length:12},()=>({type:valid(),label:'Vary the sample rate and channels. Watch the request counter.'})),
  ...repeat({type:'invalid',label:'Trigger expected 422 responses. Watch the rejection rate rise.'},6),
  ...repeat({type:'tone',label:'Return to valid audio. Three successes mark recovery in the timeline.'},9),
  {type:'metrics',label:'Verify Prometheus counters and the latency histogram.'},
  {type:'services',label:'Check service readiness and prepare the downloadable report.'}
],3000);
