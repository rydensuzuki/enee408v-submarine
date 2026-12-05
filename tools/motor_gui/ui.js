'use strict';
const $=id=>document.getElementById(id);
const names={HL:'Horizontal left',HR:'Horizontal right',VL:'Vertical left',VR:'Vertical right',LAT:'Lateral'};
let state={phase:'disconnected',events:[],targets:{}},token='',busy=false,polling=false;
const signed=v=>(v>0?'+':'')+Math.round(v)+'%';
for(const [m,name] of Object.entries(names)){
 const row=document.createElement('div');row.className='row';row.id='row-'+m;
 row.innerHTML=`<div><strong>${m}</strong><small>${name}</small></div><input aria-label="${m} signed PWM slider" id="slider-${m}" type="range" min="-50" max="50" step="1" value="0"><input aria-label="${m} PWM percent" id="value-${m}" class="percent" type="number" min="-50" max="50" step="1" value="0"><output id="last-${m}">0%</output><div class="rowbuttons"><button id="apply-${m}" class="primary" disabled>Apply ${m}</button><button id="off-${m}" disabled>Stop ${m}</button></div>`;
 $('motors').append(row);
 $('slider-'+m).oninput=e=>$('value-'+m).value=e.target.value;
 $('value-'+m).oninput=e=>{if(Number.isFinite(e.target.valueAsNumber))$('slider-'+m).value=e.target.value;};
 $('apply-'+m).onclick=()=>{try{command('/api/individual',{motor:m,effort:read(m)/100});}catch(e){$('error').textContent=e.message;}};
 $('off-'+m).onclick=()=>command('/api/individual',{motor:m,effort:0},true);
}
const descriptions={SURGE:'HL + HR',SWAY:'LAT',HEAVE:'VL + VR',YAW:'−HL + HR',ROLL:'VL − VR'};
for(const [axis,detail] of Object.entries(descriptions)){
 const box=document.createElement('div');box.className='axis';box.innerHTML=`<h3>${axis.charAt(0)+axis.slice(1).toLowerCase()}</h3><p>${detail}</p><div><button id="axis-plus-${axis}" disabled>+ ${axis.charAt(0)+axis.slice(1).toLowerCase()}</button><button id="axis-minus-${axis}" disabled>− ${axis.charAt(0)+axis.slice(1).toLowerCase()}</button></div>`;$('axes').append(box);
 for(const [kind,sign] of [['plus',1],['minus',-1]])$('axis-'+kind+'-'+axis).onclick=()=>command('/api/axis',{axis,effort:sign*Number($('mix-effort').value)/100});
}
function read(m){const v=$('value-'+m).valueAsNumber;if(!Number.isInteger(v)||Math.abs(v)>Math.round((state.limit||0)*100))throw Error(`${m}: enter an integer within the firmware PWM limit.`);return v;}
async function post(path,data={}){
 const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Bench-Token':token},body:JSON.stringify(data)});
 const result=await response.json();if(!response.ok)throw Error(result.error);state=result;render();return result;
}
async function command(path,data,stopping=false){
 if(busy||!['ready','live'].includes(state.phase)||(!stopping&&!$('confirm').checked))return;
 busy=true;render();$('error').textContent='';
 try{await post('/api/heartbeat');await post(path,data);}catch(e){$('error').textContent=e.message;}finally{busy=false;render();}
}
function render(){
 const usable=['ready','live'].includes(state.phase)&&state.capable&&!state.show?.active;
 $('status').textContent=state.phase==='ready'?'Ready · stopped':state.phase==='live'?'Running · continuous':state.phase.charAt(0).toUpperCase()+state.phase.slice(1);
 if(state.error)$('error').textContent=state.error;
 $('connect').disabled=!!state.connected||busy||!$('ports').value;
 $('disconnect').disabled=!state.connected;$('ports').disabled=!!state.connected;$('stop').disabled=!state.connected;
 $('limit').textContent=state.limit?`Firmware PWM range: −${Math.round(state.limit*100)}% to +${Math.round(state.limit*100)}%${state.capable?'':' · upload updated motor_test for continuous control'}`:'Firmware limit: waiting for connection';
 const cap=Math.round((state.limit||.5)*100);
 for(const m of Object.keys(names)){
  for(const id of ['slider-','value-']){const input=$(id+m);input.min=-cap;input.max=cap;}
  const draft=$('value-'+m).valueAsNumber;if(Number.isFinite(draft)&&Math.abs(draft)>cap){$('value-'+m).value=Math.sign(draft)*cap;$('slider-'+m).value=Math.sign(draft)*cap;}
  $('last-'+m).textContent=signed((state.targets?.[m]||0)*100);
  $('row-'+m).classList.toggle('active',!!state.targets?.[m]);
  $('apply-'+m).disabled=!usable||!$('confirm').checked||busy;
  $('off-'+m).disabled=!usable||busy||!state.targets?.[m];
 }
 $('show-effort').max=cap;$('show-value').textContent=$('show-effort').value+'%';
 $('pulse-run').disabled=state.phase!=='ready'||!state.capable||!$('confirm').checked||busy||!!state.show?.active;
 $('show-start').disabled=state.phase!=='ready'||!state.capable||!$('confirm').checked||busy||!!state.show?.active;
 $('show-stop').disabled=!state.show?.active;
 $('show-status').textContent=state.show?.active?`${state.show.step}/${state.show.total} · ${state.show.label}`:(state.show?.label||'Not started');
 for(const m of Object.keys(names))$('show-'+m).disabled=!!state.show?.active;
 $('show-effort').disabled=!!state.show?.active;
 $('all').min=-cap;$('all').max=cap;$('all-value').textContent=signed(Number($('all').value));
 $('mix-effort').max=cap;$('mix-value').textContent=Math.round(Number($('mix-effort').value))+'%';
 $('apply-all').disabled=!usable||!$('confirm').checked||busy;
 for(const a of Object.keys(descriptions))for(const k of ['plus','minus'])$('axis-'+k+'-'+a).disabled=!usable||!$('confirm').checked||busy;
 const log=$('log'),bottom=log.scrollTop+log.clientHeight>=log.scrollHeight-25;log.textContent=state.events.map(e=>`${e.time} ${e.text}`).join('\n');if(bottom)log.scrollTop=log.scrollHeight;
}
async function ports(){try{const items=await(await fetch('/api/ports')).json();$('ports').replaceChildren();for(const p of items){const o=document.createElement('option');o.value=p.port;o.textContent=p.port+' · '+p.label;$('ports').append(o);}const preferred=items.find(p=>/usbserial|usbmodem/i.test(p.port));if(preferred)$('ports').value=preferred.port;render();}catch(e){$('error').textContent=e.message;}}
$('refresh').onclick=ports;$('ports').onchange=render;
$('connect').onclick=async()=>{$('error').textContent='';$('confirm').checked=false;try{await post('/api/connect',{port:$('ports').value});}catch(e){$('error').textContent=e.message;}};
$('disconnect').onclick=async()=>{$('confirm').checked=false;try{await post('/api/disconnect');}catch(e){$('error').textContent=e.message;}};
const stop=async()=>{if(state.connected)try{await post('/api/stop');}catch(e){$('error').textContent=e.message;}};
$('stop').onclick=stop;
$('confirm').onchange=()=>{if(!$('confirm').checked&&(state.show?.active||['live','arming','starting_live','updating'].includes(state.phase)))stop();render();};
$('all').oninput=()=>{$('all-value').textContent=signed(Number($('all').value));};
$('mix-effort').oninput=()=>{$('mix-value').textContent=$('mix-effort').value+'%';};
$('copy').onclick=()=>{for(const m of Object.keys(names)){$('slider-'+m).value=$('all').value;$('value-'+m).value=$('all').value;}};
$('zero').onclick=()=>{for(const m of Object.keys(names)){$('slider-'+m).value=0;$('value-'+m).value=0;}};
$('apply-all').onclick=()=>{try{command('/api/set',{values:Object.keys(names).map(m=>read(m)/100)});}catch(e){$('error').textContent=e.message;}};
document.addEventListener('keydown',e=>{if(e.code==='Space'&&!['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName)){e.preventDefault();stop();}});
$('show-effort').oninput=()=>{$('show-value').textContent=$('show-effort').value+'%';};
$('show-start').onclick=()=>command('/api/show',{motors:Object.keys(names).filter(m=>$('show-'+m).checked),effort:Number($('show-effort').value)/100});
$('show-stop').onclick=stop;
$('save').onclick=()=>{const blob=new Blob([state.events.map(e=>`${e.time} ${e.text}`).join('\n')],{type:'text/plain'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='motor-control-'+new Date().toISOString().replace(/[:.]/g,'-')+'.log';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);};
window.addEventListener('pagehide',()=>{if(state.connected)fetch('/api/stop',{method:'POST',headers:{'Content-Type':'application/json','X-Bench-Token':token},body:'{}',keepalive:true}).catch(()=>{});});
(async()=>{token=(await(await fetch('/api/config')).json()).token;await ports();setInterval(async()=>{if(polling)return;polling=true;try{if(state.connected)await post('/api/heartbeat');state=await(await fetch('/api/state')).json();render();}catch(e){state.connected=false;state.phase='disconnected';state.error='Local app unavailable. Firmware watchdog will stop live outputs; check physical motor.';render();}finally{polling=false;}},250);})();

$("depth-link").onclick=async e=>{e.preventDefault();try{if(state.connected){await post("/api/stop");await post("/api/disconnect");}location.href="/depth";}catch(e){$("error").textContent=e.message;}};

$('pulse-form').onsubmit=e=>{e.preventDefault();command('/api/run',{motor:$('pulse-motor').value,effort:$('pulse-effort').valueAsNumber/100,duration:$('pulse-duration').valueAsNumber});};
