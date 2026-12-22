import { inspectEyes, rotation } from './math.mjs';
import { describe, irisDiameter, tuneCamera } from './camera.mjs';

const $ = id => document.getElementById(id);
const video = document.querySelector('video');
const pairingCode = hash => new URLSearchParams(hash.slice(1)).get('pair');
const local = location.hostname === 'localhost' && location.protocol === 'http:';
let token = pairingCode(location.hash);
if (!token && !local) {
  try { token = sessionStorage.getItem('tracking-resume'); } catch { /* storage disabled */ }
}
// A successful fetch only means the page opened. It cannot prove CA installation.
if (token && location.protocol === 'https:' && location.hash) {
  fetch('/arrived', {method:'POST', headers:{'X-Pair': token}}).catch(() => {});
}
let model, session;

function status(text, ready = false) {
  $('state').textContent = text;
  document.querySelector('.preview').classList.toggle('ready', ready);
}

function stop(text) {
  const old = session;
  session = null;
  old?.socket?.close();
  old?.lock?.release();
  video.srcObject?.getTracks().forEach(track => track.stop());
  video.srcObject = null;
  $('start').hidden = false;
  $('autoMode').disabled = false;
  $('mode').textContent = '';
  $('stop').hidden = true;
  $('rate').textContent = '— кадр/с';
  status(text);
}

async function loadModel() {
  const { FilesetResolver, FaceLandmarker } = await import('/model/vision_bundle.mjs');
  const files = await FilesetResolver.forVisionTasks('/model/wasm');
  return FaceLandmarker.createFromOptions(files, {
    baseOptions: { modelAssetPath: '/model/face_landmarker.task' },
    runningMode: 'VIDEO', numFaces: 1, outputFacialTransformationMatrixes: true,
  });
}

function detect(now, tuning = false) {
  const result = model.detectForVideo(video,now);
  const points = result.faceLandmarks[0];
  const matrix = result.facialTransformationMatrixes[0];
  if (!matrix || !points) return {reason:'lost'};
  const gaze = inspectEyes(points, video.videoWidth, video.videoHeight);
  if (!Array.isArray(gaze)) return {matrix,reason:gaze};
  const irisPx = tuning ? irisDiameter(points,video.videoWidth,video.videoHeight) : undefined;
  return {matrix,gaze,reason:'eyes',irisPx};
}

async function prepare(run, track) {
  const active = () => run === session && run.socket.readyState === WebSocket.OPEN;
  await tuneCamera({track, video, active, enabled:$('autoMode').checked, read:now => detect(now,true),
    waitForConfirmation:() => new Promise(resolve => { run.confirm = resolve; }),
    publish:camera => {
      if (!active()) return;
      run.socket.send(JSON.stringify({camera}));
      if (camera.stage === 'ready') $('mode').textContent = describe(camera.selected);
      else if (camera.stage === 'waiting') status('Установите телефон. Когда будете готовы, нажмите «Я готов» на ПК.');
      else if (camera.stage === 'align') status('Смотрите в центр монитора. Ждём, пока лицо будет видно в кадре…');
      else status('Подбор камеры · ' + (camera.trials.length+1) + ' из ' + camera.total +
        '. Смотрите на монитор. Не перемещайте телефон.');
    }});
  if (active()) sendFrames(run);
}

function sendFrames(run) {
  let prev = -1, last = 0, start = performance.now(), count = 0, fps = 0;
  function tick() {
    if (run !== session) return;
    const now = performance.now();
    if (video.readyState >= 2 && prev !== video.currentTime && now-last >= 32 &&
        run.socket.readyState === WebSocket.OPEN && !run.socket.bufferedAmount) {
      prev = video.currentTime;
      last = now;
      try {
        const {matrix,gaze,reason} = detect(now);
        count++;
        if (now-start >= 1000) {
          fps = Math.round(1000*count/(now-start));
          $('rate').textContent = fps + ' кадр/с';
          start = now;
          count = 0;
        }
        let frame = [];
        if (matrix) {
          const code = ['eyes','small','closed','edge'].indexOf(reason);
          frame = [...rotation(matrix.data), ...(gaze || [0,0]), Number(!!gaze), fps, code];
          status(gaze ? 'Глаза видны. Перейдите к калибровке на ПК.' :
            'Лицо видно. Приблизьте телефон или добавьте света, чтобы видеть глаза.', !!gaze);
        } else status('Лицо не найдено. Посмотрите в сторону монитора и поправьте телефон.');
        run.socket.send(JSON.stringify(frame));
      } catch (e) {
        stop('Сбой распознавания. Запустите камеру снова. ' + e.message);
        return;
      }
    }
    requestAnimationFrame(tick);
  }
  tick();
}

$('start').onclick = async () => {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    return status('Камера недоступна. Откройте HTTPS-ссылку из QR-кода в Chrome и проверьте сертификат.');
  }
  if (local && !token) {
    const setup = await fetch('/setup').then(r => r.json()).catch(() => null);
    if (setup?.urls) token = pairingCode(new URL(setup.urls.at(-1)).hash);
  }
  if (!token) return status('Отсканируйте QR-код, который сейчас показан на ПК.');
  $('start').hidden = true;
  $('autoMode').disabled = true;
  $('stop').hidden = false;
  const run = session = {};
  status('Разрешите доступ к камере…');
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: false, video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 } },
    });
    if (session !== run) {
      stream.getTracks().forEach(t => t.stop());
      return;
    }
    stream.getVideoTracks()[0].onended = () => {
      if (run === session) stop('Камера отключена.');
    };
    video.srcObject = stream;
    await video.play();
    if (session !== run) return;
    status('Загружаем модель с компьютера…');
    model ??= await loadModel();
    if (session !== run) return;
    status('Соединение с ПК…');
    const ws = run.socket = new WebSocket((location.protocol === 'https:' ? 'wss://' : 'ws://') +
      location.host + '/stream');
    ws.onopen = () => ws.send(token);
    ws.onmessage = event => {
      if (run !== session) return;
      const message = JSON.parse(event.data);
      if (message.startTuning) {
        run.confirm?.();
        return;
      }
      if (!message.resume) return;
      token = message.resume;
      if (location.hash) history.replaceState(null, '', location.pathname);
      try { sessionStorage.setItem('tracking-resume', token); } catch { /* memory only */ }
      navigator.wakeLock?.request('screen').then(lock => {
        if (session === run) run.lock = lock;
        else lock.release();
      }).catch(() => {});
      prepare(run, stream.getVideoTracks()[0]).catch(() => {
        if (run === session) stop('Не удалось подобрать режим. Повторите без автоподбора.');
      });
    };
    ws.onclose = event => {
      run.confirm?.(); // Release the waiting task. active() prevents a test after disconnect.
      if (run !== session) return;
      if (event.code === 4003) token = null;
      stop(event.code === 4003 ? 'Ссылка устарела. Сканируйте новый QR-код.' :
        event.code === 4009 ? 'Другая камера уже подключена. Остановите её на первом устройстве.' :
        'Связь с ПК прервалась. Проверьте подключение и включите камеру снова.');
    };
  } catch (e) {
    if (session === run) stop(e.name === 'NotAllowedError' ?
      'Нет доступа к камере. Проверьте разрешение для этого сайта и доступ Chrome к камере в настройках Android.' :
      'Не удалось включить трекинг. ' + e.message);
  }
};
$('stop').onclick = () => stop('Камера остановлена.');
window.addEventListener('pagehide', () => stop('Камера остановлена.'));
document.addEventListener('visibilitychange', () => {
  if (document.hidden && session) stop('Камера остановлена при скрытии страницы.');
});
