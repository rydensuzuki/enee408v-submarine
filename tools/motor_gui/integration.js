'use strict';
const $=id=>document.getElementById(id);
let state={},token='',busy=false,polling=false,received=0,capture=null,measurements=[];
const views={setup:'Check raw sensors and air zero with motor battery off.',checkout:'Compare readings before and after battery power, then pulse one motor at a time.',response:'Verify thrust direction, then let a depth crossing trigger one motor pulse.',hold:'Hold a fixed sensor reading with the vertical pair. Start with Ki = 0.',logs:'Download readings and logs before reconnecting or closing the app.'};
let view=Object.hasOwn(views,location.hash.slice(1))?location.hash.slice(1):'setup';
function renderView(){
  for(const el of document.querySelectorAll('[data-views]'))el.hidden=!el.dataset.views.split(' ').includes(view);
  for(const el of document.querySelectorAll('[data-view]')){el.setAttribute('aria-selected',String(el.dataset.view===view));el.disabled=busy;}
  $('view-description').textContent=views[view];
}
async function switchView(next){
  if(!Object.hasOwn(views,next)||busy||next===view)return;
  try{
    if(state.connected&&['arming','starting','running'].includes(state.phase))await post('/api/stop');
    if(capture){capture=null;$('measurement').textContent='Measurement cancelled: test page changed.';}
    view=next;history.replaceState(null,'','#'+view);render();
  }catch(e){$('error').textContent='Could not stop before changing pages: '+e.message;}
}
function stableReading(){
  if(!state.connected||state.phase!=='ready'||!state.zeroed||state.depth_age_ms==null||state.depth_age_ms>=350)throw Error('Connect, zero in air, and wait for fresh readings with motors stopped.');
  const rows=state.samples||[],last=rows.at(-1);if(!last)throw Error('No readings yet.');
  const recent=rows.filter(r=>r.timestamp_ms>=last.timestamp_ms-2000&&r.timestamp_ms<=last.timestamp_ms);
  if(recent.length<10||last.timestamp_ms-recent[0].timestamp_ms<1500||recent.some((r,i)=>!r.valid||!Number.isFinite(r.depth_m)||r.mode!==0||(i>0&&(r.timestamp_ms-recent[i-1].timestamp_ms>350||r.timestamp_ms<=recent[i-1].timestamp_ms))))throw Error('Hold stationary with motors stopped for at least 2 seconds.');
  const values=recent.map(r=>r.depth_m),mean=values.reduce((a,b)=>a+b,0)/values.length;
  const sd=Math.sqrt(values.reduce((sum,x)=>sum+(x-mean)**2,0)/values.length);
  if(sd>.01||Math.max(...values)-Math.min(...values)>.03)throw Error('Readings vary too much to capture: hold still and investigate noise or drift.');
  return {cm:Math.round(mean*1000)/10,sd:sd*100};
}
const number=id=>$(id).valueAsNumber;
function download(text,name,type){const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
async function post(path,data={}){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Bench-Token':token},body:JSON.stringify(data)});const result=await r.json();if(!r.ok)throw Error(result.error);state=result;return result;}
async function action(data){if(busy)return;busy=true;$('error').textContent='';render();try{await post('/api/heartbeat');await post('/api/depth',{...data,air_confirmed:$('air').checked,setup_confirmed:$('setup').checked});}catch(e){$('error').textContent=e.message;}finally{if(data.action==='zero')$('air').checked=false;busy=false;render();}}
async function stop(){capture=null;if(state.connected)try{await post('/api/stop');}catch(e){$('error').textContent='STOP delivery failed: '+e.message;}render();}
function chart(){const canvas=$('chart'),ctx=canvas.getContext('2d');ctx.clearRect(0,0,1000,220);const rows=state.samples||[];if(!rows.length)return;const end=rows.at(-1).timestamp_ms,start=end-60000;ctx.font='14px sans-serif';ctx.fillStyle='#7b8494';for(let cm=0;cm<=60;cm+=20){const y=15+cm*3;ctx.fillText(cm+' cm',5,y+4);ctx.strokeStyle='#dce2ea';ctx.beginPath();ctx.moveTo(60,y);ctx.lineTo(995,y);ctx.stroke();}for(const [field,color] of [['depth_m','#2076db'],['target_m','#d77a14']]){ctx.strokeStyle=color;ctx.lineWidth=2;ctx.beginPath();let active=false;for(const r of rows){if(r.timestamp_ms<start||!r.valid||r.depth_m===null||(field==='target_m'&&r.mode!==3)){active=false;continue;}const x=60+(r.timestamp_ms-start)/60000*935,y=15+r[field]*300;if(active)ctx.lineTo(x,y);else ctx.moveTo(x,y);active=true;}ctx.stroke();}}
function render(){
const onboard=state.autonomous_checkout||{};$('autonomous-result').textContent=JSON.stringify(onboard,null,2);$('autonomous-start').disabled=!!onboard.active||state.phase!=='ready';
const depthMode=state.profile==='integration',ready=depthMode&&state.phase==='ready',fresh=state.depth_age_ms!=null&&state.depth_age_ms<350,t=state.telemetry;
const imu=state.imu,imuFresh=state.connected&&state.imu_age_ms!=null&&state.imu_age_ms<250,o=imu?.orientation;
const vector=v=>v.map(x=>x.toFixed(2)).join(' / ');
$('imu-state').textContent=imuFresh?(o?.status||'Raw IMU acquired'):'IMU unavailable or stale';
$('angles').textContent=imuFresh&&o?vector([o.roll,o.pitch,o.yaw]):'—';
for(const [id,key] of [['accel','acceleration'],['gyro','gyro'],['mag','magnetic']])$(id).textContent=imuFresh?vector(imu[key]):'—';
$('all-outputs').textContent='Requested PWM: '+Object.entries(state.actual||{}).map(([k,v])=>k+' '+(v*100).toFixed(0)+'%').join(' · ');
$('gyro-bias').disabled=!ready||!imuFresh;$('yaw-zero').disabled=!ready||!imuFresh;
$('status').textContent=(state.phase||'disconnected').replaceAll('_',' ');$('connect').disabled=!!state.connected||busy||!$('ports').value;$('ports').disabled=!!state.connected;$('disconnect').disabled=!state.connected;$('stop').disabled=!state.connected;
for(const el of document.querySelectorAll('.motion'))el.disabled=busy||!ready||!state.zeroed||!fresh||!t?.valid||!state.integration_capable||state.imu_age_ms==null||state.imu_age_ms>250||!$('setup').checked;
$('zero').disabled=busy||!ready||!$('air').checked;$('init').disabled=busy||!ready;$('capture').disabled=!ready||!state.zeroed||!t?.valid||!!capture;
$('depth').textContent=t?.depth_m!=null?(t.depth_m*100).toFixed(1):'—';$('pressure').textContent=t?.pressure_mbar?.toFixed(2)||'—';$('temperature').textContent=t?.temperature_c?.toFixed(1)||'—';$('output').textContent=t?`${(t.vl*100).toFixed(0)}% / ${(t.vr*100).toFixed(0)}%`:'—';$('reading-status').textContent=!depthMode?'Connect with integration_test firmware':state.zeroing?'Zeroing: keep sensing face in air':!fresh?'Waiting for fresh readings':!state.zeroed?'Zero in air before testing':t?.valid?'Depth valid · mode '+['idle','pulse','crossing','depth hold'][t.mode]:'Depth unavailable';if(state.error)$('error').textContent=state.error;
for(const name of ['FRONT','SIDE','REAR']){const r=state.ranges?.[name];$('range-'+name).textContent=r?.valid?(r.distance_mm/10).toFixed(1):'—';$('range-state-'+name).textContent=!r?'Not read':r.age_ms>=1500?'STALE':r.status;}
$('range-hint').textContent=state.range_source==='pi'?(state.range_running?'Pi UART reader active · ranges are independent of ESP32 depth.':'Pi range reader stopped · check its status below.'):'Start this GUI on Pi 4 with --pi-ranges to read the three distance sensors.';
$('range-errors').textContent=Object.entries(state.range_errors||{}).map(([name,error])=>name+': '+error).join(' · ');
$('range-csv').disabled=state.range_source!=='pi';
renderView();
$('hold-current').disabled=!ready||!state.zeroed||!fresh;$('trigger-current').disabled=!ready||!state.zeroed||!fresh;
$('log').textContent=(state.events||[]).map(e=>`${e.time} ${e.text}`).join('\n');chart();}
$('autonomous-start').onclick=async()=>{try{await post('/api/autonomous-checkout',{motor_power_off:$('autonomous-power-off').checked});render();}catch(e){$('error').textContent=e.message;}};
$('setup').onchange=()=>{if(!$('setup').checked)stop();render();};$('air').onchange=render;
$('zero').onclick=()=>action({action:'zero'});$('init').onclick=()=>action({action:'init'});
$('motor-form').onsubmit=e=>{e.preventDefault();action({action:'motor',motor:$('motor').value,effort:number('motor-effort')/100,duration:number('motor-time')});};
$('gyro-bias').onclick=()=>action({action:'gyro_bias'});$('yaw-zero').onclick=()=>action({action:'yaw_zero'});
$('raw-save').onclick=async()=>{try{const r=await fetch('/api/integration.log');if(!r.ok)throw Error('Connect combined firmware first');download(await r.text(),'combined-trial.serial.log','text/plain');}catch(e){$('error').textContent=e.message;}};
$('imu-save').onclick=async()=>{try{const r=await fetch('/api/imu.jsonl');if(!r.ok)throw Error('Connect combined firmware first');download(await r.text(),'imu-trial.jsonl','application/x-ndjson');}catch(e){$('error').textContent=e.message;}};
$('pulse-form').onsubmit=e=>{e.preventDefault();action({action:'pulse',effort:number('pulse-effort')/100,duration:number('pulse-time')});};
$('trigger-form').onsubmit=e=>{e.preventDefault();action({action:'trigger',direction:$('direction').value,depth:number('trigger-depth')/100,effort:number('trigger-effort')/100,pulse_duration:number('trigger-time'),duration:number('trigger-window')*1000});};
$('hold-form').onsubmit=e=>{e.preventDefault();action({action:'hold',depth:number('hold-depth')/100,kp:number('kp'),ki:number('ki'),duration:number('hold-time')*1000});};
$('stop').onclick=stop;$('disconnect').onclick=async()=>{await stop();try{await post('/api/disconnect');}catch(e){$('error').textContent=e.message;}render();};
async function ports(){const rows=await(await fetch('/api/ports')).json();$('ports').replaceChildren(...rows.map(r=>{const o=document.createElement('option');o.value=r.port;o.textContent=r.port+' · '+r.label;return o;}));}
$('refresh').onclick=()=>ports().catch(e=>$('error').textContent=e.message);
$('connect').onclick=async()=>{try{$('error').textContent='';$('setup').checked=false;await post('/api/connect',{port:$('ports').value,profile:'integration'});}catch(e){$('error').textContent=e.message;}render();};
$('capture').onclick=()=>{const known=number('known')/100;if(!Number.isFinite(known)||known<0||known>.6)return;capture={known,until:Date.now()+20000,start:state.telemetry.timestamp_ms,values:[]};$('measurement').textContent='Measuring for 20 seconds… keep stationary.';render();};
$('csv').onclick=async()=>{try{const r=await fetch('/api/depth.csv');if(!r.ok)throw Error('Connect combined firmware first');download(await r.text(),'depth-trial.csv','text/csv');}catch(e){$('error').textContent=e.message;}};
$('range-csv').onclick=async()=>{try{const r=await fetch('/api/range.csv');if(!r.ok)throw Error('Start the Pi GUI with --pi-ranges first');download(await r.text(),'range-trial.csv','text/csv');}catch(e){$('error').textContent=e.message;}};
$('save').onclick=()=>download((state.events||[]).map(e=>`${e.time} ${e.text}`).join('\n')+'\n'+measurements.join('\n'),'depth-events.log','text/plain');
for(const el of document.querySelectorAll('[data-view]'))el.onclick=()=>switchView(el.dataset.view);
$('hold-current').onclick=()=>{try{const r=stableReading();if(r.cm<5||r.cm>55)throw Error('Captured reading must lie within the current 5–55 sensor-cm target limits. Choose another position; do not bypass the limits to hide a sensor offset.');$('hold-depth').value=r.cm;$('target-note').textContent='Fixed target captured: '+r.cm.toFixed(1)+' sensor cm (standard deviation '+r.sd.toFixed(2)+' cm). Record the ruler depth separately; do not re-zero before this trial.';$('error').textContent='';}catch(e){$('error').textContent=e.message;}};
$('trigger-current').onclick=()=>{try{const r=stableReading();if(r.cm<0||r.cm>60)throw Error('Threshold must be within 0–60 sensor cm.');$('trigger-depth').value=r.cm;$('threshold-note').textContent='Threshold captured: '+r.cm.toFixed(1)+' sensor cm. Move to the opposite side before starting.';$('error').textContent='';}catch(e){$('error').textContent=e.message;}};
document.addEventListener('keydown',e=>{if(e.code==='Space'&&!['INPUT','SELECT','TEXTAREA','BUTTON'].includes(e.target.tagName)){e.preventDefault();stop();}});
window.addEventListener('pagehide',()=>{if(state.connected&&!state.autonomous_checkout?.active)fetch('/api/stop',{method:'POST',headers:{'Content-Type':'application/json','X-Bench-Token':token},body:'{}',keepalive:true}).catch(()=>{});});
render();
(async()=>{token=(await(await fetch('/api/config')).json()).token;await ports();setInterval(async()=>{if(polling)return;polling=true;try{const old=state.telemetry?.timestamp_ms;state=await(await fetch('/api/state')).json();if(state.connected&&state.profile==='integration')await post('/api/heartbeat');if(state.telemetry?.timestamp_ms!==old)received=Date.now();if(capture){const t=state.telemetry;if(state.phase!=='ready'||!t?.valid||Date.now()-received>1000){capture=null;$('measurement').textContent='Measurement cancelled: readings lost or test state changed.';}else if(Date.now()>=capture.until){const rows=(state.samples||[]).filter(r=>r.timestamp_ms>capture.start&&r.valid&&r.depth_m!==null).map(r=>r.depth_m);if(rows.length){const mean=rows.reduce((a,b)=>a+b,0)/rows.length,sd=Math.sqrt(rows.reduce((a,b)=>a+(b-mean)**2,0)/rows.length);$('measurement').textContent=`${rows.length} samples · mean ${(mean*100).toFixed(2)} cm · error ${((mean-capture.known)*100).toFixed(2)} cm · standard deviation ${(sd*100).toFixed(2)} cm`;measurements.push(new Date().toISOString()+' · known '+(capture.known*100)+' cm · '+$('measurement').textContent);}else $('measurement').textContent='No valid samples';capture=null;}}render();}catch(e){state.ranges={};state.range_running=false;state.connected=false;state.phase='disconnected';received=0;render();$('error').textContent='App connection lost. Readings unavailable; check motors and use physical disconnect if needed.';}finally{polling=false;}},300);})();
