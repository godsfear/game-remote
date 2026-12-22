import { angles, center, fit, fitHead, errorAt, median } from './math.mjs';
import { describe } from './camera.mjs';

const $ = id => document.getElementById(id);
const middle = [.5,.5];
const grid = [middle, [.12,.16], [.5,.16], [.88,.16], [.88,.5], [.88,.84],
              [.5,.84], [.12,.84], [.12,.5]];
const checks = [[.24,.33], [.76,.67], [.5,.33], [.76,.33], [.24,.67], [.5,.67]];
const turns = ['Влево', 'Прямо', 'Вправо', 'Прямо', 'Вверх', 'Прямо', 'Вниз', 'Прямо'];
const movements = [
  'Поверните голову чуть влево', 'Поверните голову чуть вправо',
  'Чуть поднимите подбородок', 'Чуть опустите подбородок',
  'Наклоните голову к левому плечу', 'Наклоните голову к правому плечу',
];
const format = n => (Math.abs(n) < .05 ? 0 : n).toFixed(1).replace('.', ',');
let report, stopped = false;

$('shutdown').onclick = async () => {
  if (report && !confirm('Несохранённые замеры будут потеряны. Завершить эксперимент?')) return;
  try {
    const response = await fetch('/stop', {method:'POST'});
    if (!response.ok) throw Error();
    stopped = true;
    online = false;
    document.querySelector('main').textContent = 'Сервер трекинга остановлен. Вкладку можно закрыть.';
  } catch {
    $('state').textContent = 'Нет связи с сервером. Закройте консоль эксперимента.';
  }
};
const xy = pair => pair.map(v => Math.round(100*v)+'%').join(' / ');
const pose = ['yaw','pitch','roll'];
let neutral, calibration, mode, latest, lastTime, step, rows, samples, since, smooth, online = false;
let pendingHead;
const phases = {zero:'1 / 5 · Центр', turn:'2 / 5 · Проверка головы', movement:'3 / 5 · Поправка на движения головы',
  train:'4 / 5 · Калибровка взгляда', test:'5 / 5 · Проверка взгляда'};
let automatic = false;

// Select an explicitly local voice. Never let the browser fall back to an online voice.
const speech = window.speechSynthesis;
let voice, utterance, speechTimer, reminderAt;
let speechHint;
let activeProblem, problemSince, lastReminder;
let speechErrors = [];
function chooseVoice() {
  voice = speech?.getVoices().find(v => v.localService && /^ru(?:[-_]|$)/i.test(v.lang));
  $('voice').disabled = !voice;
  $('listen').disabled = !voice || !$('voice').checked;
  $('voiceState').textContent = !voice ? 'Нет локального русского голоса. Доступны текстовые подсказки.' :
    $('voice').checked ? voice.name : 'Звук выключен';
}
speech?.addEventListener('voiceschanged', chooseVoice);
chooseVoice();

function silence() {
  if (!utterance) return;
  clearTimeout(speechTimer);
  utterance = null;
  speech.cancel();
}

function say(text, stage = mode, attempt = 1) {
  silence();
  if (!voice || !$('voice').checked || document.hidden) return;
  const line = new SpeechSynthesisUtterance(text);
  line.voice = voice;
  line.lang = voice.lang;
  utterance = line;
  speechHint = attempt === 1 ? 'Голосовая подсказка…' : 'Повторяю подсказку…';
  function complete(error) {
    if (utterance !== line) return;
    clearTimeout(speechTimer);
    utterance = null;
    if (error) {
      speechErrors.push({stage, step:mode ? step+1 : null, text, attempt, error});
      if (speechErrors.length > 32) speechErrors.shift();
      speech.cancel();
      // Keep the timer paused while the local speech engine resets. A cancelled
      // utterance may still fire onend, so use a distinct pending token.
      if (attempt === 1) {
        const pending = utterance = {};
        speechTimer = setTimeout(() => {
          if (utterance !== pending) return;
          utterance = null;
          say(text, stage, 2);
        }, 250);
        return;
      }
      $('voiceState').textContent = 'Не удалось озвучить подсказку. Следующую попробуем произнести.';
    } else {
      $('voiceState').textContent = line.voice.name;
    }
    since = performance.now();
    reminderAt = since + 3500;
  }
  line.onend = () => complete();
  line.onerror = e => complete(e?.error || 'synthesis-error');
  speechTimer = setTimeout(() => complete('timeout'), 12000);
  try { speech.speak(line); } catch (e) { complete(e.name || 'exception'); }
}
$('voice').onchange = () => { silence(); chooseVoice(); };
$('listen').onclick = () => say('Голосовые подсказки включены. Смотрите на точку.', 'preview');

function command(target) {
  if (mode === 'zero') return 'Смотрите прямо в центр. Держите голову неподвижно.';
  if (mode === 'turn') return (step === 0 ? 'Проверка головы. ' : '') +
    (step % 2 ? 'Верните голову в центр.' : 'Поверните голову ' + turns[step].toLowerCase());
  if (mode === 'movement') return (step === 0 ? 'Смотрите на центральную точку. ' : '') +
    movements[step] + '. Удерживайте.';
  if (mode === 'train' && step === 0) return 'Верните голову в центр. Следите глазами за точкой.';
  const [x,y] = target;
  const column = x < .4 ? 'слева' : x > .6 ? 'справа' : 'по центру';
  const row = y < .4 ? 'вверху' : y > .6 ? 'внизу' : '';
  return (mode === 'test' && step === 0 ? 'Проверка взгляда. ' : '') + 'Точка ' + row + ' ' + column;
}

let generation, authority;
$('enlarge').onclick = () => $('zoom').showModal();
$('zoom').onclick = () => $('zoom').close();
$('certQR').onerror = () => {
  $('certState').textContent = 'Не удалось загрузить QR-код. Обновите страницу мастера.';
  $('enlarge').disabled = true;
};

function wizard(number) {
  $('steps').hidden = !authority || online;
  [...$('steps').children].forEach((item,i) => {
    if (i+1 === number) item.setAttribute('aria-current', 'step');
    else item.removeAttribute('aria-current');
  });
  $('transfer').hidden = number !== 1;
  $('install').hidden = number !== 2;
  $('card').hidden = number !== 2;
  $('certLink').hidden = number !== 1;
  $('networks').hidden = number !== 3 || !$('address').options.length;
  $('link').hidden = number !== 3;
  if (number !== 1) $('zoom').close();
  $('cameraLink').hidden = $('pair').hidden = number !== 3;
  $('again').hidden = !authority;
  if (!online) $('setup').hidden = false;
}

function configureAuthority(ca) {
  if (!ca) {
    authority = null;
    wizard(3);
    return;
  }
  if (ca.sha256 === authority?.sha256) return;
  authority = ca;
  $('certQR').src = '/tracking-ca.svg';
  $('zoomQR').src = $('certQR').src;
  $('caName').textContent = ca.name;
  $('filename').textContent = 'GameRemote-' + ca.name.split(' ').at(-1) + '.crt';
  $('validity').textContent = 'Действует до ' + ca.expires;
  $('sha').textContent = ca.sha256.match(/.{16}/g).map(row => row.match(/.{4}/g).join(' ')).join('\n');
  let known = false;
  try { known = localStorage.getItem('tracking-ca') === ca.sha256; } catch { /* optional */ }
  wizard(known ? 3 : 1);
}

$('sent').onclick = () => wizard(2);
$('skip').onclick = $('installed').onclick = () => {
  // A convenience preference on this PC, never proof of Android's trust settings.
  try { localStorage.setItem('tracking-ca', authority.sha256); } catch { /* optional */ }
  wizard(3);
};
$('back').onclick = $('again').onclick = () => wizard(1);
$('copy').onclick = async () => {
  try {
    await navigator.clipboard.writeText(authority.sha256);
    $('copy').textContent = 'Скопировано';
  } catch {
    $('copy').textContent = 'Выделите текст выше';
  }
  setTimeout(() => { $('copy').textContent = 'Копировать отпечаток'; }, 2500);
};

async function setup() {
  const res = await fetch('/setup');
  if (!res.ok) throw Error('Откройте страницу по адресу из окна программы на ПК.');
  const data = await res.json();
  generation = data.generation;
  const local = new URL(data.urls.at(-1));
  const wifi = data.urls.slice(0, -1);
  $('fingerprint').textContent = data.fingerprint;
  $('usb').hidden = !!wifi.length;
  $('wifi').hidden = !wifi.length;
  $('port').textContent = local.port + ' → 127.0.0.1:' + local.port;
  $('short').textContent = local.origin + '/phone';
  $('link').href = local.origin + '/phone';
  const list = $('address');
  const previous = list.value;
  list.replaceChildren();
  for (const url of wifi) {
    const {hostname} = new URL(url);
    list.add(new Option('Wi-Fi · ' + hostname, hostname, false, hostname === previous));
  }
  list.onchange = () => {
    $('qr').src = '/qr/' + Math.max(0, list.selectedIndex) + '?v=' + generation;
  };
  list.onchange();
  configureAuthority(data.authority);
}

let camera, confirmation;
$('confirmCamera').onclick = async () => {
  if (!confirmation || camera?.stage !== 'waiting') return;
  const id = confirmation;
  $('confirmCamera').disabled = true;
  $('cameraError').hidden = true;
  try {
    const response = await fetch('/camera/start',{method:'POST',headers:{'X-Confirmation':id}});
    if (!response.ok) throw Error();
  } catch {
    if (id === confirmation && camera?.stage === 'waiting') {
      $('confirmCamera').disabled = false;
      $('cameraError').hidden = false;
    }
  }
};

function showCamera(data, id) {
  // The camera tells its mode before the measurements of a session. A report that
  // comes while they run is a camera started again whose stop went unheard: the
  // one-place queue of the server may drop the word of the stop.
  if (online) reset('Камера отключена');
  camera = data;
  if (confirmation !== id) {
    confirmation = id;
    $('confirmCamera').disabled = !id;
    $('cameraError').hidden = true;
  }
  $('zoom').close();
  $('steps').hidden = $('setup').hidden = true;
  $('tuning').hidden = data.stage === 'ready';
  $('modes').hidden = !$('tuning').hidden;
  if (!$('tuning').hidden) {
    $('desk').hidden = true;
    $('state').textContent = 'Камера подключена';
    const waiting = data.stage === 'waiting';
    $('confirmCamera').hidden = !waiting;
    $('cameraProgress').hidden = $('candidate').hidden = waiting;
    $('cameraGuide').textContent = waiting ?
      'Закрепите телефон, проверьте лицо в кадре и устройтесь как для игры. Подбор начнётся только после вашего подтверждения.' :
      'Смотрите в центр монитора в привычной позе. Оставьте телефон неподвижным.';
    $('cameraProgress').max = data.total || 1;
    $('cameraProgress').value = data.trials.length;
    $('candidate').textContent = data.current ?
      'Проверяем ' + Math.min(data.trials.length+1,data.total) + ' из ' + data.total +
        ' · ' + describe(data.current) : 'Начнём сравнение, когда лицо будет видно в кадре 2,5 секунды подряд.';
    return;
  }
  const label = {auto:'Выбран режим', default:'Исходный режим', fallback:'Подбор не завершён. Текущий режим'};
  $('chosen').textContent = label[data.result] + ' · ' + describe(data.selected);
  $('initialMode').textContent = 'При включении камеры · ' + describe(data.initial);
  $('trials').replaceChildren();
  for (const t of data.trials) {
    const item = document.createElement('li');
    const detail = t.status === 'ok' ?
      Math.round(t.eyes*100/t.frames) + '% с обоими глазами · ' +
        (t.irisPx ? 'радужка ≈ ' + t.irisPx + ' пикс. · ' : '') +
        t.fps + ' измер./с · пропуск до ' + t.gapMs + ' мс' :
      {duplicate:'повтор режима', unavailable:'недоступно' + (t.error ? ' · ' + t.error : ''),
        noFrames:'нет кадров', lowerResolution:'пропущен, разрешение ниже исходного'}[t.status];
    item.textContent = describe(t.actual || t.requested) + ' — ' + detail;
    $('trials').append(item);
  }
}

function connect() {
  const socket = new WebSocket('ws://' + location.host + '/watch');
  socket.onmessage = event => {
    if (stopped) return;
    const frame = JSON.parse(event.data);
    if (!Array.isArray(frame)) {
      if (frame.camera) return showCamera(frame.camera,frame.confirmation);
      if (online || camera) reset('Камера отключена');

      $('connection').hidden = !frame?.arrived;
      if (frame?.arrived) {
        $('connection').textContent = 'Страница открылась на телефоне. Если Chrome не показал предупреждений, включите камеру.';
      }
      if (frame && frame.generation !== generation) {
        setup().catch(e => { $('state').textContent = e.message; });
      }
      return;
    }
    if (!online) {
      online = true;
      $('zoom').close();
      $('steps').hidden = true;
      $('setup').hidden = true;
      $('desk').hidden = false;
      $('message').textContent = 'Смотрите в центр монитора. Зафиксируем исходное положение головы с учётом угла камеры.';
    }
    const now = performance.now();
    if (now - lastTime > 400) {
      samples = [];
      since = now;
      smooth = null;
    }
    lastTime = now;
    latest = frame;
    render(frame, now);
  };
  socket.onclose = () => {
    if (stopped) return;
    generation = undefined;
    reset('Восстанавливаем соединение…');
    setTimeout(connect, 1500);
  };
}

function reset(reason) {
  finish('');
  confirmation = undefined;
  // The measurements already taken stay on screen until a new centre is set:
  // a pause of the phone must not cost a calibration that took minutes.
  if (report) report.camera ??= camera;
  camera = null;
  $('tuning').hidden = $('modes').hidden = true;
  neutral = calibration = latest = smooth = null;
  online = false;
  $('desk').hidden = true;
  $('setup').hidden = false;
  wizard(3);
  $('state').textContent = reason;
  highlight('zero');
  $('stale').hidden = !report;
}

$('download').onclick = () => {
  if (!report) return;
  const json = JSON.stringify({camera, ...report, speechErrors}, null, 2);
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([json], {type:'application/json'}));
  link.download = 'tracking-' + Date.now() + '.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};

function clearReport() {
  report = null;
  $('headResult').textContent = $('eyeResult').textContent = $('calibrationResult').textContent = '';
  $('report').hidden = document.querySelector('table').hidden = true;
  $('stale').hidden = true;
  highlight('zero');
}

function highlight(next) {
  for (const id of ['zero','train','test']) $(id).classList.toggle('accent', id === next);
}

function movementHint(delta) {
  const axis = Math.floor(step/2);
  const value = delta[axis];
  const amount = Math.abs(value);
  // Left is a negative yaw and chin up a positive pitch in the owner's reports.
  // A tilt to the left shoulder is a negative roll: the real model gave -9.9 degrees
  // for a portrait turned 10 degrees clockwise.
  const expected = step % 2 ? -rows[step-1][axis] : [-1,1,-1][axis];
  // Said from 2 degrees on, so that "a bit more" never asks for more of the wrong way.
  if (amount >= 2 && value * expected < 0) return 'В другую сторону';
  if (amount < 4) return 'Чуть сильнее';
  if (amount > 11) return 'Уменьшите угол';
  // A turn can include apparent roll just as a shoulder tilt can include yaw.
  // fitHead uses all three components and checks that the pairs are independent.
  if (axis !== 0 && Math.abs(delta[0]) > 11) return 'Чуть поверните лицо к центру';
  if (axis !== 1 && Math.abs(delta[1]) > 11) {
    return delta[1] > 0 ? 'Чуть опустите подбородок' : 'Чуть поднимите подбородок';
  }
  if (axis !== 2 && Math.abs(delta[2]) > 11) return 'Вернитесь в исходную позу и повторите движение';
  return '';
}

function render(frame, now) {
  const face = !!frame.length;
  const visible = !!frame[11];
  const delta = face && neutral ? angles(neutral, frame) : null;
  const eye = visible ? frame.slice(9,11) : null;
  const head = mode === 'train' ? pendingHead : calibration?.head;
  const within = delta && head?.accepts(delta);
  const gaze = eye && calibration && mode !== 'train' && within ?
    calibration.predict(head.correct(eye,delta)) : null;
  $('state').textContent = !face ? 'Лицо не видно' : visible ? 'Глаза видны' : 'Видно только лицо';
  $('rate').textContent = face && frame[12] ? frame[12] + ' кадр/с' : '';
  $('zero').disabled = !face;
  $('all').disabled = !visible;
  $('turn').disabled = !delta;
  $('train').disabled = !neutral || !visible;
  $('test').disabled = !calibration || !visible;
  $('free').disabled = !neutral;
  pose.forEach((id,i) => { $(id).textContent = delta ? format(delta[i])+'°' : '—'; });
  $('gaze').textContent = gaze ? xy(gaze) : '—';
  if (!mode) return;

  const eyeMode = mode === 'train' || mode === 'test' || mode === 'movement';
  const problem = !face ? 'Лицо не видно' :
    (eyeMode || mode === 'free') && !visible ? 'Оба глаза должны быть видны' :
    mode === 'movement' ? movementHint(delta) :
    (eyeMode || mode === 'free') && !within ? 'Верните голову ближе к исходному положению' : '';
  if (mode === 'free') {
    $('instruction').textContent = delta ? 'Поворот ' + format(delta[0]) +
      '°   ·   Наклон ' + format(delta[1]) + '°   ·   Крен ' + format(delta[2]) + '°' : '—';
    const inside = gaze && gaze.every(x => x >= 0 && x <= 1);
    $('cursor').hidden = !inside;
    smooth = inside && gaze.map((v,i) => smooth ? smooth[i]*.65 + v*.35 : v);
    if (smooth) position('cursor', smooth.map(v => Math.min(.992, Math.max(.008, v))));
    $('hint').textContent = (calibration ? problem : !face && problem) ||
      (gaze ? (inside ? 'Взгляд ' : 'За пределами окна · ') + xy(gaze) : 'Для отслеживания глаз пройдите калибровку взгляда');
    return;
  }
  // During a fixation reject a sweep through the requested angle.
  const moving = mode === 'movement' && delta && samples.length > 0 &&
    delta.some((v,i) => Math.abs(v-samples[0][i]) > 2);
  if (mode === 'movement') {
    const amount = delta && Math.abs(delta[Math.floor(step/2)]);
    let angle = delta ? format(amount)+'°' : '—';
    if (amount > 11 && angle === '11,0°') angle = 'больше 11°';
    if (amount < 4 && angle === '4,0°') angle = 'меньше 4°';
    const rollWarning = delta && step < 4 && Math.abs(delta[2]) > 11;
    $('cue').textContent = (problem || (moving ? 'Остановитесь' : 'Удерживайте')) +
      ' · ' + angle + (rollWarning ? ' · камера видит крен больше 11°' : ' · ориентир 6–8°');
  }
  if (utterance) {
    $('hint').textContent = speechHint;
    return;
  }
  if (activeProblem !== problem) {
    activeProblem = problem;
    problemSince = now;
  }
  if (problem || moving || document.hidden) {
    if (mode === 'movement' && !document.hidden) {
      const counts = report.movementRejections[step];
      const eyeReason = [null,'Глаз меньше 14 пикселей','Малое раскрытие век','Радужка у края глаза'];
      const reason = (!visible && eyeReason[frame[13]]) || problem || 'Остановитесь';
      counts[reason] = (counts[reason] || 0) + 1;
    }
    since = now;
    samples = [];
    $('hint').textContent = problem;
    $('target').style.setProperty('--progress', '0%');
    // Never interrupt a brief transition between poses or keep repeating
    // the same correction while the user is trying to hold a position.
    if (problem && now >= reminderAt && !document.hidden &&
        (mode !== 'movement' || (now - problemSince >= 700 && lastReminder !== problem))) {
      lastReminder = problem;
      reminderAt = now + 3500;
      say(problem);
    }
    return;
  }
  const delay = mode === 'turn' ? 1250 : mode === 'movement' ? 450 : 850;
  const elapsed = now - since - delay;
  if (elapsed >= 0) {
    if (mode === 'movement') samples.push([...delta,...eye]);
    else if (eyeMode) samples.push([...head.correct(eye,delta),...eye,...delta]);
    else samples.push(frame);
  }
  const progress = Math.max(0, Math.min(1, elapsed/850, samples.length/8));
  $('target').style.setProperty('--progress', progress*100 + '%');
  $('hint').textContent = mode === 'movement' ? 'Продолжайте смотреть в центр' :
    elapsed < 0 ? 'Подготовьтесь' :
    mode === 'turn' ? 'Удерживайте положение' : 'Смотрите на точку';
  if (progress >= 1) record();
}

function position(id, [x,y]) {
  $(id).style.left = 100*x + '%';
  $(id).style.top = 100*y + '%';
}

function next() {
  step = rows.length;
  activeProblem = lastReminder = null;
  samples = [];
  since = performance.now();
  $('target').style.setProperty('--progress','0%');
  const list = mode === 'train' ? grid : mode === 'test' ? checks : null;
  $('phase').hidden = !automatic;
  $('phase').textContent = phases[mode];
  position('target', list ? list[step] : middle);
  $('cue').hidden = mode !== 'movement';
  $('cue').textContent = '';
  $('instruction').textContent = mode === 'movement' ?
    'Смотрите в центр · ' + (step+1) + ' из 6 · ' + movements[step] :
    list ? (mode === 'train' ? 'Калибровка' : 'Проверка') + ' · ' + (step+1) + ' из ' + list.length +
      (mode === 'train' && step === 0 ? ' · Верните голову в центр' : ' · Смотрите на точку') :
    mode === 'turn' ? 'Голова · ' + turns[step] + ' · ' + (step+1) + ' из 8' : 'Смотрите прямо, не двигайте головой';
  $('hint').textContent = 'Подготовьтесь';
  reminderAt = since + 3500;
  say(command(list?.[step]));
}

function start(name) {
  if (!latest || mode || $(name).disabled) return;
  silence();
  automatic = name === 'all';
  begin(automatic ? 'zero' : name === 'train' ? 'movement' : name);
}

function begin(stage) {
  mode = stage;
  if (stage === 'zero') speechErrors = [];
  if (stage === 'movement') report.movementRejections = movements.map(() => ({}));
  rows = [];
  smooth = null;
  $('field').hidden = false;
  $('phase').hidden = true;
  $('target').hidden = mode === 'free';
  $('cursor').hidden = true;
  if (mode !== 'free') next();
}

function finish(message) {
  silence();
  automatic = false;
  mode = null;
  pendingHead = null;
  samples = rows = null;
  $('cue').hidden = true;
  $('field').hidden = true;
  $('message').textContent = message;
}

function record() {
  const frame = center(samples);
  if (mode === 'zero') {
    neutral = frame.slice(0,9);
    // The PC counts the angles for opentrack from the same centre. It keeps it
    // until another phone is paired, whatever happens to this page or its window.
    fetch('/centre', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({neutral})}).catch(() => {});
    calibration = null;
    clearReport();
    const jitter = median(samples.map(f => Math.hypot(...angles(neutral, f))));
    report = {windowCssPixels: [innerWidth,innerHeight], neutralJitterDeg: jitter};
    $('headResult').textContent = 'Разброс в покое (медиана) ' + format(jitter) + '°.';
    $('report').hidden = false;
    $('zero').classList.remove('accent');
    $('train').classList.add('accent');
    if (automatic) return begin('turn');
    finish('Центр задан. На шаге 2 смотрите в центр при шести движениях головы, затем следите за девятью точками.');
    return;
  }
  if (mode === 'turn') {
    rows.push(angles(neutral,frame));
    if (rows.length < turns.length) return next();
    const error = median([1,3,5,7].map(i => Math.hypot(...rows[i])));
    report.returnErrorDeg = error;
    report.turns = rows.map(([yaw,pitch,roll],i) => ({direction:turns[i],yaw,pitch,roll}));
    const values = [0,2,4,6].map(i => turns[i] + ' ' + format(rows[i][i < 4 ? 0 : 1]) + '°');
    $('headResult').textContent = values.join(' · ') + '. Отклонение после возврата в центр (медиана) ' +
      format(error) + '°. Для абсолютной точности нужен эталон угла.';
    $('report').hidden = false;
    if (automatic) return begin('movement');
    finish('Проверка головы завершена. У противоположных поворотов должны быть разные знаки.');
    return;
  }
  if (mode === 'movement') {
    rows.push(frame);
    if (rows.length < movements.length) return next();
    pendingHead = fitHead(rows);
    if (!pendingHead) return finish('Не удалось разделить движения. Повторите шаг 2, двигая головой по одной оси за раз.');
    return begin('train');
  }
  const corrected = frame.slice(0,2);
  const raw = frame.slice(2,4);
  if (mode === 'train') {
    rows.push({corrected,raw,target:grid[step]});
    if (rows.length < grid.length) return next();
    const predict = fit(rows.map(r => [...r.corrected,...r.target]));
    if (!predict) return finish('Движение глаз неразличимо. Проверьте освещение, приблизьте камеру и повторите шаги 1 и 2.');
    const baseline = fit(rows.map(r => [...r.raw,...r.target]));
    calibration = {head:pendingHead, predict, baseline};
    report.calibration = {method:'pose-pairs-v1', limitsDeg:pendingHead.limits};
    $('calibrationResult').textContent = 'Диапазон поправки · поворот, наклон, крен: ' +
      pendingHead.limits.map(a => '±'+format(a)+'°').join(' / ');
    $('train').classList.remove('accent');
    $('test').classList.add('accent');
    delete report.gaze;
    $('eyeResult').textContent = '';
    document.querySelector('table').hidden = true;
    if (automatic) return begin('test');
    finish('Калибровка готова. Нажмите «3. Проверить взгляд», чтобы измерить ошибку на 6 новых точках и добавить её в отчёт.');
    return;
  }
  const target = checks[step];
  const actual = calibration.predict(corrected);
  const uncorrected = calibration.baseline?.(raw);
  const baseline = uncorrected ?
    {actual:uncorrected, ...errorAt(uncorrected,target,innerWidth,innerHeight)} : null;
  rows.push({target, actual, ...errorAt(actual, target, innerWidth, innerHeight),
    headDeg:frame.slice(4), baseline});
  if (rows.length < checks.length) return next();
  report.gaze = {points:rows, medianPx:median(rows.map(r=>r.px)),
    medianPercent:median(rows.map(r=>r.percent)), zoneHits:rows.filter(r=>r.hit).length,
    cellHits:rows.filter(r=>r.cellHit).length,
    medianXPx:median(rows.map(r=>Math.abs(r.xPx))), medianYPx:median(rows.map(r=>Math.abs(r.yPx))),
    outside:rows.filter(r=>!r.inside).length,
    baselineMedianPx:calibration.baseline ? median(rows.map(r=>r.baseline.px)) : null};
  const tbody = document.querySelector('tbody');
  tbody.replaceChildren();
  for (const r of rows) {
    const line = tbody.insertRow();
    for (const label of [xy(r.target), xy(r.actual), Math.round(r.px)+' px',
      Math.round(r.xPx)+' / '+Math.round(r.yPx)+' px',
      r.baseline ? Math.round(r.baseline.px)+' px' : '—', format(r.percent)+'%',
      !r.inside ? 'Вне окна' : r.cellHit ? 'Да' : r.hit ? 'Верх и низ перепутаны' : 'Нет']) {
      line.insertCell().textContent = label;
    }
  }
  $('report').hidden = document.querySelector('table').hidden = false;
  $('eyeResult').textContent = 'Медианная ошибка ' + Math.round(report.gaze.medianPx) +
    ' px (' + format(report.gaze.medianPercent) + '% диагонали окна). ' +
    (calibration.baseline ? 'Без поправки ' + Math.round(report.gaze.baselineMedianPx) + ' px. ' :
      'Без поправки калибровка невозможна. ') + 'Максимум ' +
    Math.round(Math.max(...rows.map(r=>r.px))) + ' px. Верная горизонтальная зона ' +
    report.gaze.zoneHits + ' из ' + rows.length + '. Верная ячейка сетки 3×2 — ' +
    report.gaze.cellHits + ' из ' + rows.length + '. Вне окна ' + report.gaze.outside + '.';
  finish('Проверка завершена. Координаты даны в процентах ширины и высоты окна от его левого верхнего угла.');
  say('Проверка завершена. Результаты на экране.', 'finish');
}

for (const id of ['all','zero','turn','train','test','free']) $(id).onclick = () => start(id);
$('cancel').onclick = () => finish('Измерение остановлено. Сохранены результаты завершённых этапов.');
window.addEventListener('pagehide', silence);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) silence();
  else if (mode && mode !== 'free') next();
});
document.addEventListener('keydown', e => {
  if (mode && e.key === 'Escape') $('cancel').click();
});
window.addEventListener('resize', () => {
  if (!online) return;
  neutral = calibration = null;
  highlight('zero');
  $('stale').hidden = !report;
  finish('Размер окна изменился. Задайте центр и повторите калибровку.');
});
// A pause in the stream is not a lost camera. The server tells when the camera
// is gone, 12 seconds without a word at most. Until then the calibration stands:
// it depends on where the phone and the head are, not on the Wi-Fi. The step in
// hand starts its count again with the next frame.
setInterval(() => {
  if (!online || performance.now() - lastTime <= 1200) return;
  $('state').textContent = 'Нет свежих измерений';
  $('cursor').hidden = true;
}, 300);

// What the PC knows of opentrack and of the centre. When the view in the game
// does not turn, this line tells on whose side the pause is.
const OPENTRACK = {
  absent:'opentrack не запущен. Запустите его, выберите вход «UDP over network» и нажмите Start.',
  silent:'opentrack запущен, но не слушает сеть. Выберите в нём вход «UDP over network» и нажмите Start.',
  listening:'opentrack слушает порт {port}.',
  fixed:'Повороты головы предназначены opentrack на {address}.',
  unknown:'Этот ПК не может узнать, запущен ли opentrack. Повороты головы идут на {address}.',
};
async function showOpentrack() {
  if (stopped) return;
  let data;
  try { data = await (await fetch('/opentrack')).json(); } catch { return; }
  $('opentrack').hidden = data.state === 'off';
  if (data.state === 'off') return;
  const waits = data.state === 'absent' || data.state === 'silent';
  $('opentrack').textContent = OPENTRACK[data.state].replace('{address}', data.address)
    .replace('{port}', data.address.split(':').pop()) +
    (data.centred ? (waits ? ' Центр задан.' : ' Центр задан, повороты уходят.') :
      ' Центр не задан: нажмите «1. Задать центр».');
}
setInterval(showOpentrack, 2000);
showOpentrack();
setup().then(connect).catch(e => { $('state').textContent = e.message; });
