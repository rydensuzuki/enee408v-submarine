const ui = Object.fromEntries(
  ['status', 'instructions', 'air', 'reconnect', 'connect', 'start', 'stop', 'error', 'refresh',
   'run', 'summary', 'graph', 'download'].map(id => [id, document.getElementById(id)])
);
let state;
let pending = false;
let reconnecting = false;
let reading = false;
let chartPoints = [];
let loadedRun = '';
let preferredRun = '';

async function request(path, options = {}) {
  const result = await fetch(path, {cache: 'no-store', ...options});
  const data = await result.json();
  if (!result.ok) throw new Error(data.error || 'Request failed.');
  return data;
}

function controls() {
  const busy = !state || state.busy || pending;
  ui.reconnect.hidden = false;
  ui.reconnect.disabled = reconnecting;
  ui.connect.disabled = busy;
  ui.start.disabled = busy || !state.connected || !ui.air.checked;
  ui.air.disabled = busy;
  ui.stop.hidden = !(state?.active && state.run?.startsWith('run-'));
  ui.stop.disabled = pending;
}

function render(data) {
  state = data;
  ui.status.textContent = 'Connect to the ESP32';
  ui.instructions.textContent = 'Connect checks the Bar30 with motors off.';
  if (data.active && data.run?.startsWith('check-')) {
    ui.status.textContent = 'Checking the Bar30…';
  } else if (data.active && data.run?.startsWith('run-')) {
    if (data.seconds > 0) {
      ui.status.textContent = data.seconds > 10 ? `Lower the sub · ${data.seconds}s` : `Release the sub · ${data.seconds}s`;
      ui.instructions.textContent = data.seconds > 10
        ? 'Hold the sub level with the sensing face about 20 cm underwater. Release with 10 seconds left.'
        : 'Let go now. Keep the line slack. Leave the sub untouched through the direction check and depth hold.';
    } else if (data.seconds === null) {
      ui.status.textContent = 'Checking pressure and zeroing in air…';
      ui.instructions.textContent = 'Keep the sub level and wait for the countdown before lowering it.';
    } else if (data.phase === 'settle') {
      ui.status.textContent = 'Waiting for the sub to settle';
      ui.instructions.textContent = 'The motors are off. Leave the sub free to move so it can measure its natural drift.';
    } else if (data.phase.startsWith('direction_')) {
      ui.status.textContent = 'Checking vertical thrust direction';
      ui.instructions.textContent = 'The sub is testing which way each motor command moves it. Leave the retrieval line slack.';
    } else if (data.phase === 'depth_hold') {
      ui.status.textContent = 'Holding 20 cm';
      ui.instructions.textContent = 'The Pi is logging depth and making short corrections for 30 seconds.';
    } else {
      ui.status.textContent = 'Test running on the Pi';
      ui.instructions.textContent = 'Allow about 2½ minutes from launch, then retrieve the sub and reconnect for results.';
    }
  } else if (data.busy) {
    ui.status.textContent = 'ESP32 in use';
    ui.instructions.textContent = 'A test or check is already running on the Pi.';
  } else if (data.run?.startsWith('run-') && data.summary) {
    ui.status.textContent = data.summary.status === 'completed' ? 'Test complete' : 'Test stopped';
    ui.instructions.textContent = data.summary.error || 'The Pi saved the results below.';
  } else if (data.connected) {
    ui.status.textContent = 'Connected · Bar30 responding';
    ui.instructions.textContent = 'Keep the sub level with the sensing face in air before starting.';
  } else if (data.summary?.error) {
    ui.status.textContent = 'Connection check stopped';
    ui.instructions.textContent = data.summary.error;
  }

  const selected = ui.run.value;
  if (Array.from(ui.run.options).map(option => option.value).join() !== data.runs.join()) {
    ui.run.replaceChildren(...data.runs.map(name => {
      const time = name.match(/^run-(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z$/);
      const label = time ? new Date(`${time[1]}-${time[2]}-${time[3]}T${time[4]}:${time[5]}:${time[6]}Z`).toLocaleString() : name;
      return new Option(label, name);
    }));
    if (!data.runs.length) ui.run.add(new Option('No test runs yet', ''));
    ui.run.value = data.runs.includes(selected) ? selected : data.runs[0] || '';
  }
  if (preferredRun && data.runs.includes(preferredRun)) {
    ui.run.value = preferredRun;
    preferredRun = '';
  }
  ui.run.disabled = !data.runs.length;
  controls();
}

async function poll() {
  if (pending || reading || reconnecting) return;
  reading = true;
  try {
    const prior = state;
    const status = await request('/api/status');
    if (pending) return;
    render(status);
    if (ui.run.value && (ui.run.value !== loadedRun || (prior?.active && !state.active))) {
      await loadResult();
    }
  } catch {
    if (reconnecting) return;
    state = null;
    controls();
    ui.status.textContent = 'Connection to the Pi lost';
    ui.instructions.textContent = 'A launched test runs on the Pi. Click Reconnect Pi once the sub is back above water.';
  } finally {
    reading = false;
  }
}

async function reconnect() {
  if (reconnecting) return;
  reconnecting = true;
  ui.error.hidden = true;
  ui.status.textContent = 'Reconnecting to the Pi…';
  controls();
  try {
    await request('/local/reconnect', {method: 'POST'});
  } catch (error) {
    ui.error.textContent = error.message;
    ui.error.hidden = false;
  } finally {
    reconnecting = false;
    controls();
    await poll();
    if (state && ui.run.value) await loadResult();
  }
}

async function action(kind) {
  if (pending) return;
  pending = true;
  ui.error.hidden = true;
  controls();
  try {
    const data = await request('/api/' + kind, {
      method: 'POST', headers: kind === 'start' ? {'X-Air-Zero': 'confirmed'} : {}
    });
    if (kind === 'start') {
      preferredRun = data.run;
      ui.air.checked = false;
    }
    render(data);
  } catch (error) {
    ui.error.textContent = error.message;
    ui.error.hidden = false;
    if (kind === 'start') ui.air.checked = false;
  } finally {
    pending = false;
    controls();
  }
}

function drawChart(points) {
  ui.graph.hidden = points.length < 2;
  if (ui.graph.hidden) return;
  const canvas = ui.graph;
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  const ctx = canvas.getContext('2d');
  ctx.scale(ratio, ratio);
  const left = 45, right = width - 12, top = 23, bottom = height - 24;
  const minDepth = Math.min(0, ...points.map(p => p[1]));
  const maxDepth = Math.max(.30, ...points.map(p => p[1]));
  const maxTime = points.at(-1)[0] || 1;
  const x = t => left + t / maxTime * (right - left);
  const y = d => top + (d - minDepth) / (maxDepth - minDepth) * (bottom - top);

  ctx.font = '12px system-ui';
  ctx.fillStyle = '#b4c5ce';
  ctx.fillText('Depth (cm)', left, 13);
  ctx.fillText('Time (s)', right - 48, height - 4);
  for (const depth of [0, .1, .2, .3]) {
    ctx.strokeStyle = '#42525a';
    ctx.beginPath();
    ctx.moveTo(left, y(depth));
    ctx.lineTo(right, y(depth));
    ctx.stroke();
    ctx.fillText(String(Math.round(depth * 100)), left - 25, y(depth) + 4);
  }
  const colors = ['#8eeaca', '#ffd190'];
  for (const field of [1, 2]) {
    ctx.strokeStyle = colors[field - 1];
    ctx.setLineDash(field === 2 ? [6, 4] : []);
    ctx.beginPath();
    let started = false;
    for (const p of points) {
      if (p[field] === null) continue;
      if (started) ctx.lineTo(x(p[0]), y(p[field]));
      else ctx.moveTo(x(p[0]), y(p[field]));
      started = true;
    }
    ctx.stroke();
  }
  ctx.fillStyle = colors[1];
  if (points.some(p => p[2] !== null)) ctx.fillText('Dashed = target', right - 96, 13);
}

async function loadResult() {
  const name = ui.run.value;
  if (!name) return;
  try {
    const result = await request('/api/result?run=' + encodeURIComponent(name));
    if (ui.run.value !== name) return;
    loadedRun = name;
    chartPoints = result.points;
    drawChart(chartPoints);
    const summary = result.summary;
    if (!summary) ui.summary.textContent = 'This run is still saving data. Refresh after retrieval.';
    else if (summary.error) ui.summary.textContent = 'Stopped: ' + summary.error;
    else if (Number.isFinite(summary.hold_rmse_m)) {
      const inBand = Number.isFinite(summary.hold_fraction_in_band)
        ? ` ${Math.round(summary.hold_fraction_in_band * 100)}% of readings within ±${(100 * summary.hold_deadband_m).toFixed(1)} cm.`
        : '';
      ui.summary.textContent = `Target: ${(100 * summary.target_m).toFixed(1)} cm. RMS depth error: ${(100 * summary.hold_rmse_m).toFixed(1)} cm.${inBand}`;
    } else ui.summary.textContent = 'Test complete.';
    ui.download.href = '/csv?run=' + encodeURIComponent(name);
    ui.download.hidden = !result.points.length;
  } catch {
    ui.summary.textContent = 'Results unavailable. Reconnect and try Refresh.';
  }
}

ui.reconnect.addEventListener('click', reconnect);
ui.connect.addEventListener('click', () => action('connect'));
ui.start.addEventListener('click', () => { if (ui.air.checked) action('start'); });
ui.stop.addEventListener('click', () => action('stop'));
ui.air.addEventListener('change', controls);
ui.run.addEventListener('change', loadResult);
ui.refresh.addEventListener('click', async () => { await poll(); await loadResult(); });
window.addEventListener('resize', () => drawChart(chartPoints));
controls();
poll();
setInterval(poll, 800);
