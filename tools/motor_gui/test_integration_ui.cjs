// Pure UI logic tests with fake DOM/transport; never opens a serial port.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/integration.html','utf8');
const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
assert.equal(new Set(ids).size,ids.length,'element IDs must be unique');
const element=()=>({value:'',checked:false,hidden:false,disabled:false,textContent:'',dataset:{},setAttribute(k,v){this[k]=v;},getContext(){return {clearRect(){}};}});
const elements=Object.fromEntries(ids.map(id=>[id,element()]));elements.ports.value='/dev/ttyUSB0';
const panels=[...html.matchAll(/data-views="([^"]+)"/g)].map(m=>Object.assign(element(),{dataset:{views:m[1]}}));
const tabs=['setup','checkout','response','hold','logs'].map(view=>Object.assign(elements['tab-'+view],{dataset:{view}}));
const c=vm.createContext({console,Date,Math,Number,Object,Error,JSON,document:{getElementById:id=>elements[id],querySelectorAll:q=>q==='[data-views]'?panels:q==='[data-view]'?tabs:[],addEventListener(){}},location:{hash:''},history:{replaceState(){}},window:{addEventListener(){}},fetch:()=>new Promise(()=>{}),setTimeout(){},setInterval(){}});
vm.runInContext(fs.readFileSync(__dirname+'/integration.js','utf8'),c);
const run=s=>vm.runInContext(s,c);
run(`chart=()=>{}; state={profile:'integration',connected:true,phase:'ready',zeroed:true,depth_age_ms:10,samples:Array.from({length:21},(_,i)=>({timestamp_ms:i*100,valid:1,mode:0,depth_m:.237}))};`);
assert.equal(run('stableReading().cm'),23.7);
run("$('hold-current').onclick()");assert.equal(elements['hold-depth'].value,23.7);
run('state.samples[10].depth_m=.35');assert.throws(()=>run('stableReading()'),/vary too much/);
run('state.samples[10].depth_m=.237;state.samples[10].valid=0');assert.throws(()=>run('stableReading()'),/at least 2 seconds/);
run('state.samples[10].valid=1;state.depth_age_ms=500');assert.throws(()=>run('stableReading()'),/fresh readings/);
run(`state.depth_age_ms=10;state.samples.forEach(r=>r.depth_m=.8);$('hold-current').onclick()`);
assert.match(elements.error.textContent,/5–55/);assert.equal(elements['hold-depth'].value,23.7,'invalid capture must not replace target');
(async()=>{
 run(`var requests=[];post=async(path)=>{requests.push(path);state.phase='stopping';return state;};state.phase='running';`);
 await run("switchView('response')");assert.equal(run('view'),'response');assert.equal(run('requests[0]'),'/api/stop');
 assert.equal(elements['tab-response']['aria-selected'],'true');
 run(`state.phase='running';post=async()=>{throw Error('link failed');};`);
 await run("switchView('hold')");assert.equal(run('view'),'response','failed stop must keep original screen');
 console.log('Integration UI tests passed: target capture, noise/stale/invalid rejection, tabs and stop-before-switch.');
})().catch(e=>{console.error(e);process.exitCode=1;});
