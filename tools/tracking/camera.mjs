import { median } from './math.mjs';

// Only expose capture settings. deviceId, groupId and labels stay local.
export function actualMode(track, video) {
  const s = track.getSettings?.() || {};
  const mode = {width:s.width || video.videoWidth, height:s.height || video.videoHeight,
    frameRate:Math.round((s.frameRate || 0)*100)/100};
  if (Number.isFinite(s.exposureCompensation)) mode.exposure = s.exposureCompensation;
  if (Number.isFinite(s.zoom)) mode.zoom = s.zoom;
  if (['none','manual','single-shot','continuous'].includes(s.focusMode)) mode.focus = s.focusMode;
  return mode;
}

export function describe(mode) {
  let text = mode.width + ' × ' + mode.height;
  if (mode.frameRate) text += ' · ' + mode.frameRate + ' кадр/с';
  if (mode.zoom != null) text += ' · ×' + mode.zoom;
  if (mode.exposure != null) text += ' · EV ' + mode.exposure.toFixed(1);
  if (mode.focus) text += ' · ' + ({none:'без фокусировки', continuous:'автофокус',
    manual:'ручной фокус', 'single-shot':'разовый фокус'})[mode.focus];
  return text;
}

const key = m => [m.width,m.height,m.frameRate,m.exposure,m.zoom,m.focus].join('/');
const inRange = (v, range) => v >= (range?.min ?? 0) && v <= (range?.max ?? Infinity);
const pixels = m => m.width * m.height;

export function candidates(initial, caps) {
  const modes = [];
  const portrait = initial.width < initial.height;
  const rate = Math.min(30, caps.frameRate?.max || 30);
  function add(w,h,frameRate) {
    const [width,height] = portrait ? [h,w] : [w,h];
    const mode = {width,height,frameRate};
    if (pixels(mode) >= pixels(initial) && inRange(width,caps.width) && inRange(height,caps.height) &&
        inRange(frameRate,caps.frameRate) &&
        ![initial,...modes].some(m => m.width === width && m.height === height &&
          Math.abs(m.frameRate-frameRate) < 0.5)) modes.push(mode);
  }
  add(1280,720,rate);
  add(1280,720,20);
  add(1920,1080,rate);
  add(2560,1440,rate);
  add(3840,2160,rate);
  return modes;
}

// Try one change at a time, only if we can restore the original value.
function adjustments(mode, caps) {
  const options = [];
  if (mode.focus && mode.focus !== 'continuous' && caps.focusMode?.includes('continuous')) {
    options.push({focus:'continuous'});
  }
  for (const [field,range,increment] of [['exposure',caps.exposureCompensation,0.33],
                                         ['zoom',caps.zoom,0.25]]) {
    if (mode[field] == null || !Number.isFinite(range?.max)) continue;
    const step = range.step || increment;
    const value = mode[field] + Math.max(1,Math.round(increment/step))*step;
    if (inRange(value,range) && value - mode[field] <= 0.5) options.push({[field]:value});
  }
  return options;
}

// Apparent diameter of the smaller iris in the input frame. This estimates
// sampling density, not optical sharpness or the accuracy of gaze prediction.
export function irisDiameter(points, width, height) {
  function distance(a,b) {
    return Math.hypot((points[a].x-points[b].x)*width, (points[a].y-points[b].y)*height);
  }
  const diameter = i => (distance(i+1,i+3) + distance(i+2,i+4))/2;
  return Math.min(diameter(468),diameter(473));
}

export function score(t) {
  if (t.status !== 'ok' || t.frames < 8 || !t.eyes) return 0;
  // Saturate the throughput bonus so fast, low-detail frames don't dominate.
  const detail = Math.sqrt(Math.max(1,t.irisPx || 0));
  return detail * (t.eyes/t.frames)**2 * Math.min(18,t.fps) / (1 + t.gapMs/1000);
}

export function bestTrial(trials) {
  // Prefer the original / earlier setting when a change buys less than 5%.
  return trials.reduce((best,t) => score(t) > score(best)*1.05 ? t : best);
}

const sleep = ms => new Promise(resolve => setTimeout(resolve,ms));

const controlName = {focus:'focusMode', exposure:'exposureCompensation', zoom:'zoom'};
const controls = mode => ({focus:mode.focus, exposure:mode.exposure, zoom:mode.zoom});

async function resize(track, mode) {
  const {width,height,frameRate} = mode;
  await track.applyConstraints({width:{ideal:width},height:{ideal:height},
    ...(frameRate ? {frameRate:{ideal:frameRate}} : {})});
}

export async function tuneCamera({track, video, read, active, publish, enabled, waitForConfirmation}) {
  const get = () => actualMode(track,video);
  // Chromium handles camera controls separately from stream dimensions. One
  // control per call, and only one that differs from what the camera has now:
  // a control the driver refuses to write must not keep the others from
  // changing or from going back.
  async function write(field, value) {
    if (value != null && get()[field] !== value) {
      await track.applyConstraints({advanced:[{[controlName[field]]:value}]});
    }
  }
  async function apply(mode, set) {
    await resize(track,mode);
    for (const [field,value] of Object.entries(set || {})) await write(field,value);
  }
  if (enabled && track.applyConstraints) {
    const waiting = () => publish({stage:'waiting',initial:get(),trials:[],total:0});
    waiting();
    const heartbeat = setInterval(waiting,2500);
    try {
      await waitForConfirmation();
    } finally {
      clearInterval(heartbeat);
    }
    if (!active()) return;
  }
  // The phone may have been rotated while positioning it.
  const initial = get();
  const trials = [];
  const report = {stage:'align',initial,trials,total:0};
  const ready = result => publish({...report,stage:'ready',selected:get(),current:undefined,result});
  if (!enabled || !track.applyConstraints) return ready('default');
  let caps;
  try { caps = track.getCapabilities?.() || {}; } catch { caps = {}; }
  const modes = candidates(initial,caps);
  report.total = 1 + modes.length;
  publish(report);
  let last = -1, previous = performance.now()-32;
  async function sample() {
    while (active()) {
      await new Promise(resolve => requestAnimationFrame(resolve));
      const now = performance.now();
      if (!active()) return null;
      if (video.readyState >= 2 && last !== video.currentTime && now-previous >= 32) {
        last = video.currentTime;
        previous = now;
        return read(now);
      }
      if (now-previous > 1800) return null;
    }
    return null;
  }
  async function measure(requested, set) {
    report.current = requested;
    publish(report);
    const trial = {requested,status:'unavailable'};
    try {
      if (trials.length) await apply(requested,set);
    } catch (e) {
      // The name of the error and of the refused constraint, for the saved report.
      const error = [e?.name,e?.constraint].filter(Boolean).join(' ').slice(0,80);
      if (error) trial.error = error;
      trials.push(trial);
      return;
    }
    await sleep(500);
    if (!active()) return;
    trial.actual = get();
    if (pixels(trial.actual) < pixels(initial)) {
      trial.status = 'lowerResolution';
      trials.push(trial);
      return;
    }
    if (trials.some(t => t.status === 'ok' && key(t.actual) === key(trial.actual))) {
      trial.status = 'duplicate';
      trials.push(trial);
      return;
    }
    Object.assign(trial,{frames:0,eyes:0,gapMs:0,small:0,closed:0,edge:0,lost:0});
    const diameters = [];
    const start = performance.now();
    let gapStart;
    previous = start-32;
    while (active() && performance.now()-start < 2000) {
      const frame = await sample();
      if (!frame) break;
      const {reason,irisPx} = frame;
      if (reason === 'eyes' && irisPx > 0) diameters.push(irisPx);
      const now = performance.now();
      trial.frames++;
      trial[reason]++;
      if (reason !== 'eyes') gapStart ??= now;
      if (gapStart != null) trial.gapMs = Math.max(trial.gapMs,Math.round(now-gapStart));
      if (reason === 'eyes') gapStart = undefined;
    }
    trial.status = trial.frames ? 'ok' : 'noFrames';
    if (diameters.length) trial.irisPx = Math.round(median(diameters)*10)/10;
    trial.fps = Math.round(10000*trial.frames/(performance.now()-start))/10;
    trials.push(trial);
  }

  // Keep the pairing alive even when the face is temporarily out of view.
  const timer = setInterval(() => { if (active()) publish(report); }, 2500);
  try {
    let since = performance.now();
    while (active()) {
      const frame = await sample();
      if (!frame) return active() && ready('fallback');
      if (frame.reason === 'lost') since = performance.now();
      if (performance.now()-since >= 2500) break;
    }
    report.stage = 'testing';
    for (const m of [initial,...modes]) {
      if (!active()) return;
      await measure(m);
    }
    if (!active()) return;
    const base = bestTrial(trials).actual || initial;
    const tweaks = adjustments(base,caps);
    report.total += tweaks.length;
    let undo;
    for (const change of tweaks) {
      if (!active()) return;
      // Put the previous control back, then change this one alone.
      await measure({...base,...change},{...undo,...change});
      undo = Object.fromEntries(Object.keys(change).map(field => [field,base[field]]));
    }
    if (!active()) return;
    const best = bestTrial(trials);
    const target = score(best) ? best.actual : initial;
    if (key(get()) !== key(target)) {
      await apply(target,controls(target));
      await sleep(500);
    }
    if (active() && score(best) && key(get()) === key(target)) return ready('auto');
  } catch {
    // Some drivers accept a setting but fail when delivering the first frames.
  } finally {
    clearInterval(timer);
  }
  if (!active()) return;
  // Best effort, each part alone. The report says what actually remained.
  try { await resize(track,initial); } catch { /* the present size stays */ }
  for (const [field,value] of Object.entries(controls(initial))) {
    try { await write(field,value); } catch { /* the present value stays */ }
  }
  if (active()) ready('fallback');
}
