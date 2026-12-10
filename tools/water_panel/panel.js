const $ = id => document.getElementById(id);
const pages = ['motors', 'sensors', 'heave', 'camera'];
let page = 'motors';
let state;
let local = {};
let pending = false;
let polling = false;
let plotted = [];
let motorTrace = [];
const motorChannels = ['HL','HR','VL','VR','LAT'];
let loaded = '';
let followRun = '';
let dirtyPi = false;

async function request(path, method = 'GET', headers = {}) {
  const result = await fetch(path, {method, headers, cache: 'no-store'});
  const data = await result.json();
  if (!result.ok) throw new Error(data.error || 'Request failed.');
  return data;
}

function showPage(id) {
  page = id;
  pages.forEach(name => { $(name).hidden = name !== id; });
  document.querySelectorAll('[data-page]').forEach(button => {
    if (button.dataset.page === id) button.setAttribute('aria-current','page');
    else button.removeAttribute('aria-current');
  });
  controls();
}

function controls() {
  const blocked = pending || local.busy;
  const available = state?.console === 2 && state.usb;
  const sensor = state?.active && state.test === 'sensors';
  const canStart = available && !blocked && (!state.busy || sensor);
  $('connect').disabled = blocked;
  $('reconnect').disabled = blocked;
  document.querySelectorAll('[data-maint]').forEach(button => {
    button.disabled = blocked || Boolean(state?.busy);
  });
  $('stop').disabled = !state?.active || blocked;
  $('pulse-button').disabled = !canStart || !$('bench-ready').checked;
  $('read-sensors').disabled = !available || Boolean(state?.busy) || blocked;
  $('zero').disabled = !sensor || blocked || !state?.telemetry;
  $('start-hold').disabled = !canStart || !$('wet-ready').checked;
  $('direction').disabled = $('start-hold').disabled;
  $('hold-ascent').hidden = !state?.hold_ascent_available;
  $('hold-ascent').disabled = $('start-hold').disabled || !state?.hold_ascent_available;
  $('camera-dry').disabled = !state?.camera_available || state.busy || blocked;
  $('camera-hold').disabled = $('hold-ascent').disabled || !state?.camera_available;
  $('power').max = state?.depth_hold_max_power_pct ?? 50;
  const benchLimit = $('bench-max-power');
  benchLimit.max = state?.bench_max_power_pct ?? 50;
  if (state && !benchLimit.dataset.custom) benchLimit.value = benchLimit.max;
  applyBenchLimits();
  $('duration').disabled = $('continuous').checked;
}

function runMessage(data) {
  if (!data) return 'When the Pi is back above water, reconnect to recover results.';
  if (data.console !== 2) return 'Click Upload Pi code to enable these controls on this Pi.';
  if (data.test==='camera') return data.active ? 'Dry camera checkout. Motors off.' :
    (data.summary?.error || (data.summary?.end_reason==='operator_stop' ? 'Dry recording stopped.' : 'Dry camera checkout finished.'));
  if (!data.usb) return 'ESP32 USB is not detected.';
  if (!data.active) {
    const result = data.summary;
    if (!result) return 'No test running.';
    if (result.error) return 'Stopped · ' + result.error;
    if (result.end_reason === 'surfaced' && result.end_phase?.startsWith('direction_')) {
      return 'Surfaced during the direction check. Depth hold never started.';
    }
    if (result.end_reason === 'surfaced') return 'Stopped and disarmed on surfacing.';
    if (result.end_reason === 'ascent_time_limit') return 'Ascent time limit reached. Motors disarmed.';
    if (data.test === 'bench') return 'Bench pulse finished.';
    return 'Test complete.';
  }
  if (data.test === 'bench') return 'Bench pulse running · keep clear.';
  if (data.test === 'sensors') return 'Bar30 live · all motors off.';
  if (data.phase === 'await_immersion') return 'Air zero complete. Lower the sub to the target depth, release level and keep clear.';
  if (data.phase === 'release_clearance') return 'Immersion detected. Motors off while you release the sub and clear the tank.';
  if (data.seconds > 10) return 'Lower and hold level · ' + data.seconds + ' s until release countdown ends.';
  if (data.seconds > 0) return 'Release the sub now · ' + data.seconds + ' s remaining.';
  if (data.seconds === null) return 'Keep the Bar30 in air while it zeroes.';
  if (data.phase === 'settle') return 'Recording the motors-off baseline.';
  if (data.phase?.startsWith('direction_')) return 'Checking vertical thrust direction.';
  if (data.phase === 'depth_hold') return 'Holding target depth.';
  if (data.phase === 'final_ascent') return 'Ascending at the selected max power.';
  if (data.phase === 'final_motors_off') return 'Checking that motor outputs are off.';
  return 'Test running on the Pi.';
}

function display(data) {
  state = data;
  if (!data) loaded = '';
  $('status').textContent = data ? 'Pi connected' : 'Pi disconnected';
  $('run-status').textContent = runMessage(data);
  const camera = data?.camera;
  $('camera-status').textContent = camera?.error || ({starting:'Starting camera…',recording:'Camera recording on Pi.',saved:'Camera recording saved.'}[camera?.status] || '');
  const preview=$('camera-preview');
  preview.hidden=!(page==='camera' && data?.active && data.test==='camera' && data.preview_available);
  if (!preview.hidden) preview.src='/preview.jpg?run='+encodeURIComponent(data.run)+'&t='+Date.now();
  const live = data?.telemetry;
  const outputs = data?.motor_outputs;
  $('live-output').textContent = outputs ? 'Reported PWM · '+Object.entries(outputs)
    .filter(([,value])=>Number.isFinite(value))
    .map(([name,value])=>name.toUpperCase()+' '+Math.round(value*100)+'%').join(' · ') : '';
  $('pressure').textContent = live ? live.pressure.toFixed(2) + ' mbar' : '—';
  $('temperature').textContent = live ? live.temperature.toFixed(2) + ' °C' : '—';
  $('sensor-depth').textContent = Number.isFinite(live?.depth_cm) ? live.depth_cm.toFixed(1) + ' cm' : '—';
  const names = data?.runs || [];
  const current = $('runs').value;
  if (Array.from($('runs').options).map(option => option.value).join() !== names.join()) {
    $('runs').replaceChildren(...names.map(name => new Option(name, name)));
    if (!names.length) $('runs').add(new Option('No results yet', ''));
    else $('runs').value = names.includes(current) ? current : names[0];
  }
  if (followRun && names.includes(followRun)) {
    $('runs').value = followRun;
    followRun = '';
  }
  $('runs').disabled = !names.length;
  controls();
}

async function poll() {
  if (polling || pending) return;
  polling = true;
  try {
    local = await request('/local/status');
    if (!dirtyPi && local.pi) $('pi').value = local.pi;
    $('notice').textContent = local.message || '';
    if (local.error) $('error').textContent = local.error;
    const prior=state;
    try { display(await request('/api/status')); }
    catch { display(undefined); }
    if (!$('runs').value) setRecording('',false);
    if ($('runs').value && ($('runs').value!==loaded || (prior?.active && !state?.active))) await result();
  } catch (error) {
    $('error').textContent=error.message;
  } finally {
    polling=false;
    controls();
  }
}

async function action(path, values={}, headers={}) {
  if (pending) return;
  pending=true;
  $('error').textContent='';
  controls();
  try {
    if (path==='/api/start' && values.test!=='camera') {
      const inputs = {label:'setup-label',mass:'setup-mass',ballast:'setup-ballast',notes:'setup-notes'};
      for (const [name,id] of Object.entries(inputs)) {
        if (!$(id).checkValidity()) {
          $(id).closest('details').open=true;
          $(id).reportValidity();
          return;
        }
        if ($(id).value.trim()) values[name]=$(id).value.trim();
      }
    }
    const query = new URLSearchParams(values).toString();
    if (path==='/api/start' && values.test!=='bench') $('wet-ready').checked=false;
    const data = await request(path+(query?'?'+query:''),'POST',headers);
    if (path==='/api/start') {
      followRun=data.run;
    }
    if (path.startsWith('/api/')) display(data);
    else if (data.accepted) local.busy=true;
  } catch (error) {
    $('error').textContent=error.message;
  } finally {
    pending=false;
    controls();
    await poll();
  }
}

function connect(force=false) {
  dirtyPi=true;
  return action('/local/reconnect',{pi:$('pi').value, force:force ? '1' : '0'});
}

function maintain(name) {
  const isolated=['firmware','reset-esp'].includes(name);
  if (isolated && !window.confirm('Is motor-driver power physically disconnected, with the Pi and ESP32 powered separately from the motors?')) return;
  return action('/local/'+name,{pi:$('pi').value,settings:$('upload-settings').checked?'1':'0'},isolated?{'X-Motor-Power':'isolated'}:{});
}

function startHeave(test) {
  if (!$('wet-ready').checked || !$('depth').reportValidity() || !$('power').reportValidity()) return;
  if (test==='hold' && !$('duration').reportValidity()) return;
  if (test==='hold_ascent' && !state?.hold_ascent_available) return;
  const values={test, depth:$('depth').value, power:$('power').value};
  if (test==='hold') values.duration=$('duration').value;
  return action('/api/start',values,{'X-Air-Zero':'confirmed'});
}

function trend(canvas, points, low, high, ticks, label, units) {
  const width=canvas.clientWidth, height=canvas.clientHeight, ratio=window.devicePixelRatio||1;
  canvas.width=width*ratio; canvas.height=height*ratio;
  const ctx=canvas.getContext('2d');
  ctx.scale(ratio,ratio);
  const last=points[points.length-1][0]||1;
  const X=t=>46+t/last*(width-60);
  const Y=v=>24+(v-low)/(high-low)*(height-48);
  ctx.font='12px system-ui'; ctx.fillStyle='#b4c5ce'; ctx.fillText(label,46,14);
  ctx.fillText('0 s',46,height-4); ctx.fillText(last.toFixed(1)+' s',width-54,height-4);
  for (const value of ticks) {
    if (value<Math.min(low,high) || value>Math.max(low,high)) continue;
    ctx.beginPath(); ctx.strokeStyle='#405159';
    ctx.moveTo(46,Y(value)); ctx.lineTo(width-14,Y(value)); ctx.stroke();
    ctx.fillText(Math.round(value*100)+units,2,Y(value)+4);
  }
  for (const series of [1,2]) {
    ctx.beginPath(); ctx.strokeStyle=series===1?'#9be5cf':'#ffd190';
    ctx.setLineDash(series===2?[5,5]:[]);
    let first=true;
    for (const p of points) {
      if (!Number.isFinite(p[series])) { first=true; continue; }
      if (first) ctx.moveTo(X(p[0]),Y(p[series]));
      else ctx.lineTo(X(p[0]),Y(p[series]));
      first=false;
    }
    ctx.stroke();
  }
}

function draw() {
  const depths=plotted.map(p=>p[1]).filter(Number.isFinite);
  $('chart').hidden=depths.length<2;
  if (depths.length>=2) {
    const targets=plotted.map(p=>p[2]).filter(Number.isFinite);
    trend($('chart'),plotted,Math.min(0,...depths),Math.max(.30,...depths,...targets),
          [0,.1,.2,.3,.4,.5,.6],'Depth (cm) · dashed: target','');
  }
  const available=motorChannels.map((name,i)=>motorTrace.some(p=>Number.isFinite(p[1][i])));
  $('motor-result').hidden=!available.some(Boolean);
  if ($('motor-result').hidden) return;
  for (const option of $('result-motor').options) option.disabled=!available[motorChannels.indexOf(option.value)];
  let idx=motorChannels.indexOf($('result-motor').value);
  if (!available[idx]) {
    idx=available.indexOf(true);
    $('result-motor').value=motorChannels[idx];
  }
  const points=motorTrace.map(p=>[p[0],p[1][idx],p[2][idx]]);
  const scale=points.some(([,reported,commanded])=>Math.abs(reported)>.5 || Math.abs(commanded)>.5) ? 1 : .5;
  trend($('motor-chart'),points,scale,-scale,[-scale,-scale/2,0,scale/2,scale],
        motorChannels[idx]+' PWM · dashed: command','%');
}

let runnerStartInVideo=null;
function setRecording(name, available, offset=null) {
  const video=$('recording');
  runnerStartInVideo=offset;
  const src=available ? '/camera.mp4?run='+encodeURIComponent(name) : null;
  if (video.getAttribute('src')!==src) {
    if (src) video.setAttribute('src',src);
    else video.removeAttribute('src');
    video.load();
  }
  video.hidden=!src;
  videoDepth();
}

function videoDepth() {
  const video=$('recording');
  const t=video.currentTime-runnerStartInVideo;
  const row=plotted.reduce((best,p)=>Math.abs(p[0]-t)<Math.abs((best?.[0] ?? Infinity)-t) ? p : best,null);
  $('video-depth').textContent= !video.hidden && Number.isFinite(runnerStartInVideo) && row &&
    Math.abs(row[0]-t)<.5 && Number.isFinite(row[1]) ? 'Depth at playhead · '+(row[1]*100).toFixed(1)+' cm' : '';
}
$('recording').addEventListener('timeupdate',videoDepth);

async function result() {
  const name=$('runs').value;
  if (name!==loaded) setRecording('',false);
  if (!name) return;
  try {
    const data=await request('/api/result?run='+encodeURIComponent(name));
    if ($('runs').value!==name) return;
    loaded=name; plotted=data.points;
    motorTrace=data.motor_points || [];
    setRecording(name,data.video,data.camera?.runner_start_in_video_s);
    draw();
    const s=data.summary;
    const parts=[];
    if (!s && !data.camera?.error) parts.push('Recording…');
    if (s) {
      if (s.error) parts.push(s.error);
      if (s.motor_pulses) parts.push(s.motor_pulses.map(p=>p.motor+' '+Math.round(p.reported*100)+'% peak PWM').join(', ')+'.');
      if (Number.isFinite(s.initial_drift_m_s)) parts.push('Motors-off drift '+(100*s.initial_drift_m_s).toFixed(2)+' cm/s (positive is deeper).');
      const c=s.configuration || {};
      const setup=[c.label,Number.isFinite(c.vehicle_mass_g)?c.vehicle_mass_g+' g total':null,
                  Number.isFinite(c.ballast_g)?c.ballast_g+' g ballast':null,c.notes].filter(Boolean);
      if (setup.length) parts.push(setup.join(' · ')+'.');
      if (typeof s.positive_command_deepens==='boolean') parts.push('Forward thrust '+(s.positive_command_deepens?'deepens':'raises')+' the sub.');
      if (Number.isFinite(s.hold_rmse_m)) parts.push('Target '+(s.target_m*100).toFixed(1)+' cm · RMS error '+(s.hold_rmse_m*100).toFixed(1)+' cm.');
      if (Number.isFinite(s.ascent_elapsed_s)) parts.push('Ascent '+s.ascent_elapsed_s.toFixed(1)+' s.');
      if (s.end_reason==='surfaced') parts.push(s.end_phase?.startsWith('direction_')
        ? 'Surfaced during the direction check. Depth hold never started.' : 'Stopped on surfacing.');
      if (s.stop_verified) parts.push('Disarm and zero motor output confirmed.');
    }
    if (data.camera?.error && data.camera.error!==s?.error) parts.push(data.camera.error);
    if (data.sample_count) parts.push(data.sample_count+' samples.');
    const range=data.pressure_range;
    if (range && Number.isFinite(range[0])) parts.push('Pressure '+range.map(p=>p.toFixed(2)).join('–')+' mbar.');
    $('summary').textContent=parts.join(' ') || 'Run saved.';
    $('csv').href='/csv?run='+encodeURIComponent(name);
    $('csv').hidden=!(data.sample_count || plotted.length || s?.motor_pulses?.length || s?.test==='sensors');
    for (const [id,key] of [['events','events'],['serial','serial'],['configuration','configuration'],['summary-file','summary']]) {
      $(id).hidden=!(data.files || []).includes(key);
      $(id).href='/run-file?run='+encodeURIComponent(name)+'&file='+key;
    }
  } catch {
    $('summary').textContent='Results are unavailable until the Pi reconnects.';
  }
}

document.querySelectorAll('[data-page]').forEach(button=>button.addEventListener('click',()=>showPage(button.dataset.page)));
document.querySelectorAll('[data-maint]').forEach(button=>button.addEventListener('click',()=>maintain(button.dataset.maint)));
$('pi').addEventListener('input',()=>{ dirtyPi=true; });
$('connect').addEventListener('click',()=>connect());
$('reconnect').addEventListener('click',()=>connect(true));
function applyBenchLimits() {
  for (const [limit,setting] of [['bench-max-power','bench-power'],['bench-max-pulse','pulse']]) {
    const maximum=$(limit).checkValidity() ? $(limit).value : $(limit).max;
    $(setting).max=maximum;
    if (Number($(setting).value)>Number(maximum)) $(setting).value=maximum;
  }
}
for (const id of ['bench-max-power','bench-max-pulse']) {
  try {
    const saved=localStorage.getItem('submarine:'+id);
    if (saved) {
      $(id).value=saved;
      $(id).dataset.custom='1';
    }
  } catch {}
  $(id).addEventListener('input',()=>{ $(id).dataset.custom='1'; });
  $(id).addEventListener('change',()=>{
    if ($(id).checkValidity()) {
      try { localStorage.setItem('submarine:'+id,$(id).value); } catch {}
    }
    applyBenchLimits();
  });
}
applyBenchLimits();
$('motor-form').addEventListener('submit',event=>{
  event.preventDefault();
  if (!$('bench-ready').checked) return;
  action('/api/start',{test:'bench',motor:$('motor').value,sign:$('sign').value,
                       power:$('bench-power').value,pulse:$('pulse').value,
                       max_power:$('bench-max-power').value,max_pulse:$('bench-max-pulse').value},
         {'X-Air-Zero':'confirmed'});
});
$('heave-form').addEventListener('submit',event=>{
  event.preventDefault();
  startHeave($('continuous').checked ? 'continuous' : 'hold');
});
$('camera-dry').addEventListener('click',()=>action('/api/start',{test:'camera'}));
$('camera-hold').addEventListener('click',()=>startHeave('camera_hold'));
$('direction').addEventListener('click',()=>startHeave('direction'));
$('hold-ascent').addEventListener('click',()=>startHeave('hold_ascent'));
$('read-sensors').addEventListener('click',()=>action('/api/start',{test:'sensors'}));
$('zero').addEventListener('click',()=>{
  if (window.confirm('Is the Bar30 sensing face in air?')) action('/api/sensors/zero',{}, {'X-Air-Zero':'confirmed'});
});
$('stop').addEventListener('click',()=>action('/api/stop'));
['bench-ready','wet-ready','continuous'].forEach(id=>$(id).addEventListener('change',controls));
$('runs').addEventListener('change',result);
$('result-motor').addEventListener('change',draw);
for (const id of ['setup-label','setup-mass','setup-ballast','setup-notes']) {
  try { $(id).value=localStorage.getItem('submarine:'+id) || ''; } catch {}
  $(id).addEventListener('change',()=>{ try { localStorage.setItem('submarine:'+id,$(id).value); } catch {} });
}
window.addEventListener('resize',draw);
poll();
setInterval(poll,750);
