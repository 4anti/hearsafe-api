"""Build the offline walkthrough from the live diagram, without any network dependencies."""
from pathlib import Path

source = Path("index.html").read_text(encoding="utf8")


def fragment(start, end):
    offset = source.index(start)
    return source[offset:source.index(end, offset) + len(end)]


page = fragment("<!doctype html>", "</head>").replace("Audio lab", "Offline preview")
page += """
<body class="dark"><main style="max-width:940px;padding-block:32px">
<div class="mono" style="color:#cbfa78">HEARSAFE &nbsp; / &nbsp; OFFLINE SIMULATION</div>
<h1 style="margin:12px 0">Follow a request</h1>
<p>Try a valid WAV or reject a malformed file. All results are simulated in this tab.
No uploads, API calls or monitoring services are running here.</p>
"""
page += fragment('<section class="card panel" id="trace">', '</section>')
page += """
<section class="card panel">
<div class="row"><h2>Simulated traffic</h2><button id="auto">Run recovery demo</button></div>
<p id="summary">Three rejections followed by six valid requests.</p>
<ul id="events"></ul></section>
<footer>For real measurements, run START.bat with Docker Desktop or follow the README.</footer>
</main>
"""
page += fragment('<script id="traceScript">', '</script>')
page += """
<script>
const get=id=>document.getElementById(id);
get('traceNote').textContent='Metrics travel through Prometheus. Alloy forwards logs to Loki. Grafana queries both sources.';
let total=0, rejected=0, timer;
function simulate(ok){
  const code=ok?200:422;
  const id='demo-'+(++total);
  if(!ok) rejected++;
  traceResponse(code,id,Math.floor(Math.random()*18)+3);
  get('summary').textContent=total+' simulated requests / '+rejected+' rejected';
  const row=document.createElement('li');
  row.className=ok?'good':'bad';
  row.textContent=id+' · HTTP '+code+(ok?' · Valid audio':' · Invalid WAV header');
  get('events').prepend(row);
  if(get('events').children.length>9)get('events').lastChild.remove();
}
get('traceOk').onclick=()=>simulate(true);
get('traceBad').onclick=()=>simulate(false);
get('auto').onclick=()=>{
  function stop(){
    clearInterval(timer);
    timer=null;
    get('auto').textContent='Run recovery demo';
    get('traceOk').disabled=get('traceBad').disabled=false;
  }
  if(timer)return stop();
  get('traceOk').disabled=get('traceBad').disabled=true;
  get('auto').textContent='Stop demo';
  let n=0;
  function tick(){
    simulate(++n>3);
    if(n===9)stop();
  }
  timer=setInterval(tick,2100);
  tick();
};
</script></body></html>
"""
Path("PREVIEW.html").write_text(page, encoding="utf8")
