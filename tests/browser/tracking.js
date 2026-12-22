// Run from the repo root after preparing the tracking assets. No camera is used.
// PYTHON=.venv/.../python node tests/browser/tracking.js
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const net = require('node:net');

async function checkMath() {
  const { angles, fit, fitHead, errorAt, eyes } = await import('../../tools/tracking/math.mjs');
  const rad = Math.PI / 180;
  const c = Math.cos(27*rad), s = Math.sin(27*rad);
  const a = Math.cos(14*rad), b = Math.sin(14*rad);
  const base = [c,s,0, -s,c,0, 0,0,1];
  const tilted = [c*a,s*a,-b, -s,c,0, c*b,s*b,a];
  const [yaw,pitch,roll] = angles(base,tilted);
  assert.ok(Math.abs(yaw+14)<1e-6 && Math.hypot(pitch,roll)<1e-6);
  // Roll stays the same through a turn. The neutral camera is itself tilted.
  const r = 6.4*rad;
  const combined = [...tilted];
  for (let i=0; i<3; i++) {
    combined[i] = tilted[i]*Math.cos(r) + tilted[i+3]*Math.sin(r);
    combined[i+3] = -tilted[i]*Math.sin(r) + tilted[i+3]*Math.cos(r);
  }
  const turned = angles(base,combined);
  assert.ok(Math.abs(turned[0]+14)<1e-6 && Math.abs(turned[2]-6.4)<1e-6);
  assert.equal(fit([[1,1,0,0],[1,1,1,1]]), null);
  assert.deepEqual(errorAt([1.5,0],[.5,0],300,400), {px:300,xPx:300,yPx:0,percent:60,
    inside:false,sameZone:false,sameCell:false,hit:false,cellHit:false});
  // The right third, the wrong half: a hit by the old count, not a cell of the 3×2 grid.
  const mixed = errorAt([.5,.7],[.5,.33],300,400);
  assert.ok(mixed.hit && mixed.sameZone && !mixed.sameCell && !mixed.cellHit);
  assert.ok(Math.abs(mixed.yPx-148) < 1e-9 && mixed.xPx === 0);
  assert.ok(errorAt([.2,.6],[.24,.67],300,400).cellHit);
  for (const xy of [[1.16,1.49],[1.03,.32],[.76,-.01]]) {
    const result = errorAt(xy,[.76,.33],5072,1312);
    assert.ok(result.sameZone && !result.inside && !result.hit);
  }
  // A left/right camera offset changes the intercept and mixes both image axes.
  const poses = [[-7,1,2],[6,-1,-2],[1,8,-2],[0,-7,1],[-2,1,-7],[1,-1,8]];
  for (const side of [-1,1]) {
    const eye = ([x,y],[yaw,pitch,roll]) => [
      .48 + side*.05 + .18*x + side*.03*y + .006*yaw - .002*pitch + side*.001*roll,
      -.07 + .09*y - side*.02*x + .001*yaw + .004*pitch - .002*roll,
    ];
    const model = fitHead(poses.map(p => [...p,...eye([.5,.5],p)]));
    assert.ok(!model.accepts([7,0,0]) && model.accepts([5,-4,3]));
    const project = fit([[.12,.16],[.5,.5],[.12,.84],[.88,.16],[.88,.84]].map((t,i) => {
      const pose = poses[i].map(n=>n*.35);
      return [...model.correct(eye(t,pose),pose),...t];
    }));
    const other = [5,-4,3], target = [.24,.67];
    const actual = project(model.correct(eye(target,other),other));
    assert.ok(errorAt(actual,target,5072,1312).px < 1e-6);
  }
  assert.equal(fitHead([]),null);
  assert.equal(fitHead(poses.map(()=>[5,5,5,.4,.1])),null);
  assert.equal(fitHead(poses.map((_,i)=>Array(5).fill(i%2 ? -5 : 5))),null);
  const points = [];
  for (const [l,r,iris,top,bottom] of [[33,133,468,159,145],[362,263,473,386,374]]) {
    points[l] = {x:0,y:.5};
    points[r] = {x:1,y:.5};
    points[iris] = {x:.5,y:.5};
    points[top] = {x:.5,y:.4};
    points[bottom] = {x:.5,y:.6};
  }
  assert.deepEqual(eyes(points,100,100), [.5,0]);
  points[145] = points[159];
  assert.equal(eyes(points,100,100), null);
  console.log('OK rotation, degenerate fit, unclamped error, blink');
}

async function checkCamera(browser, base) {
  const {candidates,bestTrial,actualMode} = await import('../../tools/tracking/camera.mjs');
  const initial = {width:720,height:1280,frameRate:30};
  assert.deepEqual(actualMode({getSettings:()=>({...initial,deviceId:'private'})},{}),initial);
  const portrait = candidates(initial,{width:{max:1440},height:{max:2560}});
  assert.ok(portrait.some(m=>m.width===1440 && m.height===2560));
  assert.ok(portrait.every(m=>m.width<=1440 && m.height<=2560));
  assert.ok(portrait.every(m=>m.width*m.height>=720*1280));
  assert.ok(candidates({width:1920,height:1080,frameRate:30},{}).every(m=>m.width>=1920));
  const stable = {status:'ok',fps:20,frames:40,eyes:40,gapMs:0};
  assert.equal(bestTrial([stable,{...stable,fps:24,gapMs:500},{...stable,fps:30,eyes:30}]),stable);
  const fast = {...stable,fps:25,irisPx:10};
  const detailed = {...stable,fps:18,irisPx:15,eyes:38,gapMs:25};
  assert.equal(bestTrial([fast,detailed]),detailed);
  assert.equal(bestTrial([fast,{...detailed,fps:8}]),fast);
  const pc = await browser.newPage();
  const phone = await browser.newPage();
  const errors = [];
  for (const page of [pc,phone]) page.on('pageerror',e=>errors.push(String(e)));
  // The same on every machine: a PC without a voice. The page then keeps to the
  // written prompts and its box "voice" is off. A machine of the CI has no
  // Russian voice of its own, the owner's PC has one.
  await pc.addInitScript(() => Object.defineProperty(window,'speechSynthesis',{value:undefined}));
  await pc.goto(base);
  await pc.waitForSelector('#qr[src]');
  const {urls} = await (await pc.request.get(base+'/setup')).json();
  await phone.addInitScript(() => {
    window.calls = {read:0,apply:0};
    window.controls = [];
    const settings = {width:1280,height:720,frameRate:30,zoom:1,exposureCompensation:0,
      focusMode:'continuous',deviceId:'private'};
    const track = {
      getSettings:()=>({...settings}),
      getCapabilities:()=>({width:{min:1280,max:3840},height:{min:720,max:2160},
        zoom:{min:1,max:4,step:.25},exposureCompensation:{min:-2,max:2,step:.33},
        focusMode:['continuous']}),
      applyConstraints:async ({width,height,frameRate,advanced})=>{
        if (advanced) {
          // The driver takes a zoom and refuses to write the exposure and the focus,
          // though it shows both among its settings.
          window.controls.push(Object.keys(advanced[0]).join());
          if (!('zoom' in advanced[0])) throw new DOMException('refused','NotSupportedError');
          settings.zoom = advanced[0].zoom;
          return;
        }
        window.calls.apply++;
        if (width.ideal===2560) throw Error();
        if (frameRate.ideal===20) return Object.assign(settings,{width:640,height:480});
        if (width.ideal===3840) return;
        Object.assign(settings,{width:width.ideal,height:height.ideal,frameRate:frameRate.ideal});
      },
      stop:()=>{},
    };
    navigator.mediaDevices.getUserMedia = async () => ({
      getTracks:()=>[track],getVideoTracks:()=>[track],
    });
    const video = HTMLVideoElement.prototype;
    Object.defineProperties(video,{
      srcObject:{writable:true,value:null}, currentTime:{get:()=>performance.now()/1000},
      videoWidth:{get:()=>settings.width},videoHeight:{get:()=>settings.height},
      readyState:{get:()=>window.paused ? 0 : 4},play:{value:async()=>{}},
    });
  });
  await phone.route('**/model/vision_bundle.mjs', route=>route.fulfill({
    contentType:'text/javascript',
    body:`
      export const FilesetResolver = {forVisionTasks:()=>({})};
      export const FaceLandmarker = {createFromOptions:()=>({detectForVideo(video) {
        window.calls.read++;
        const points = Array.from({length:478},()=>({x:0.5,y:0.5}));
        for (const center of [468,473]) {
          const r = center===468 ? 4 : 5;
          points[center+1].x+=r/video.videoWidth;
          points[center+3].x-=r/video.videoWidth;
          points[center+2].y+=r/video.videoHeight;
          points[center+4].y-=r/video.videoHeight;
        }
        for (const i of [33,362]) points[i].x=.495;
        for (const i of [133,263]) points[i].x=.505;
        for (const i of [159,386]) points[i].y=.49;
        for (const i of [145,374]) points[i].y=.51;
        return {faceLandmarks:[points],facialTransformationMatrixes:[
          {data:[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]}]};
      }})};
    `,
  }));
  await phone.goto(base+'/phone'+new URL(urls.at(-1)).hash);
  await phone.click('#start');
  await pc.waitForSelector('#confirmCamera');
  assert.ok(!await pc.isVisible('#all'));
  assert.ok(!await pc.isVisible('#cameraProgress'));
  await pc.reload();
  await pc.waitForSelector('#confirmCamera');
  await pc.waitForTimeout(12500); // longer than the server's stream timeout
  assert.deepEqual(await phone.evaluate(()=>window.calls),{read:0,apply:0});
  assert.match(await phone.innerText('#state'),/Я готов/);
  const [start] = await Promise.all([pc.waitForRequest('**/camera/start'),pc.click('#confirmCamera')]);
  const headers = {'X-Confirmation':start.headers()['x-confirmation'],Origin:base};
  assert.equal((await pc.request.post(base+'/camera/start',{headers})).status(),409);
  await pc.waitForSelector('#cameraProgress');
  await pc.waitForSelector('#desk');
  assert.match(await pc.innerText('#chosen'),/1920 × 1080/);
  await pc.reload();
  await pc.waitForSelector('#desk');
  assert.match(await pc.innerText('#chosen'),/1920 × 1080/);
  assert.equal(await pc.isDisabled('#voice'),true);
  assert.match(await pc.innerText('#voiceState'),/Нет локального русского голоса/);
  await pc.click('#zero');
  await pc.waitForSelector('#download');
  // The PC has the centre too: it counts the angles for opentrack itself. The
  // page says what the PC knows, so that a view that does not turn has a reason.
  await pc.waitForFunction(() => /на 127\.0\.0\.1:9\. Центр задан, повороты уходят/
    .test(document.getElementById('opentrack').textContent));
  const centred = async () => (await (await pc.request.get(base+'/opentrack')).json()).centred;
  for (let i = 0; i < 40 && !await centred(); i++) await pc.waitForTimeout(50);
  assert.equal(await centred(),true);
  const [download] = await Promise.all([pc.waitForEvent('download'),pc.click('#download')]);
  const {camera} = JSON.parse(require('node:fs').readFileSync(await download.path(),'utf8'));
  assert.equal(camera.initial.width,1280);
  assert.equal(camera.selected.width,1920);
  assert.equal(camera.result,'auto');
  assert.ok(camera.trials[0].small>0);
  assert.ok(camera.trials.some(t=>t.status==='lowerResolution'));
  assert.ok(camera.trials.some(t=>t.status==='ok' && t.irisPx===8));
  assert.ok(camera.trials.some(t=>t.status==='duplicate'));
  assert.ok(camera.trials.some(t=>t.status==='unavailable' && t.error==='Error'));
  // One control per call, and the report says why the camera refused it.
  assert.ok(camera.trials.some(t=>t.requested.exposure===.33 && t.error==='NotSupportedError'));
  // The refused exposure did not cost the zoom its trial, and the zoom went back
  // though the focus cannot be written: only what differs is sent.
  assert.ok(camera.trials.some(t=>t.status==='ok' && t.actual.zoom===1.25));
  assert.deepEqual(await phone.evaluate(()=>window.controls),['exposureCompensation','zoom','zoom']);
  assert.equal(camera.selected.zoom,1);
  assert.ok(!JSON.stringify(camera).includes('private'));
  // A pause in the stream is not a lost camera: the centre stays.
  await phone.evaluate(() => { window.paused = true; });
  await pc.waitForFunction(() => document.getElementById('state').textContent === 'Нет свежих измерений');
  await pc.waitForTimeout(1500);
  assert.equal(await pc.isVisible('#desk'),true);
  assert.equal(await pc.isVisible('#stale'),false);
  await phone.evaluate(() => { window.paused = false; });
  await pc.waitForFunction(() => document.getElementById('state').textContent === 'Глаза видны');
  assert.equal(await pc.isEnabled('#train'),true);
  await phone.click('#stop');
  await pc.waitForSelector('#setup');
  // The same tab will come back: the phone has not moved, the centre stays.
  assert.equal(await centred(),true);
  // The results outlive the camera, with the mode they were measured in.
  const [kept] = await Promise.all([pc.waitForEvent('download'),pc.click('#download')]);
  const later = JSON.parse(require('node:fs').readFileSync(await kept.path(),'utf8'));
  assert.equal(later.camera.selected.width,1920);
  assert.ok(later.neutralJitterDeg >= 0);
  assert.match(await pc.innerText('#stale'),/Калибровка сброшена/);
  const before = await phone.evaluate(()=>window.calls);
  await phone.click('#start');
  await pc.waitForSelector('#confirmCamera');
  assert.equal((await pc.request.post(base+'/camera/start',{headers})).status(),409);
  assert.equal((await pc.request.post(base+'/camera/start')).status(),403);
  assert.deepEqual(await phone.evaluate(()=>window.calls),before);
  await phone.click('#stop');
  await pc.waitForSelector('#setup');
  await phone.uncheck('#autoMode');
  await phone.click('#start');
  await pc.waitForSelector('#desk');
  assert.match(await pc.innerText('#chosen'),/Исходный режим/);
  await phone.click('#stop');
  await pc.waitForSelector('#setup');
  assert.deepEqual(errors,[]);
  await phone.close();
  await pc.close();
  console.log('OK explicit readiness, idle/reload, stale confirmation, iris size, resolution floor, export, opt-out');
}

async function checkWizard(browser, base) {
  const page = await browser.newPage();
  // Exercise the first-run UI without trusting certificates or touching a real profile.
  let hash = '0123456789ABCDEF'.repeat(4);
  await page.route('**/setup', async route => {
    const response = await route.fetch();
    const data = await response.json();
    data.urls.unshift('https://192.168.1.2:8741/phone#pair=test');
    data.authority = {name:'Game Remote Tracking CA AABB1234',sha256:hash,expires:'01.01.2031'};
    await route.fulfill({response, json:data});
  });
  await page.route('**/tracking-ca.svg', route => route.fulfill({
    contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128"></svg>'
  }));
  await page.goto(base);
  await page.waitForSelector('#transfer');
  await page.waitForSelector('#certQR[src]');
  assert.equal(await page.getAttribute('#certQR','src'),'/tracking-ca.svg');
  assert.equal(await page.locator('#networks').isVisible(),false);
  await page.click('#enlarge');
  await page.waitForSelector('#zoomQR');
  await page.keyboard.press('Escape');
  await page.waitForSelector('#zoom',{state:'hidden'});
  assert.equal(await page.locator('#qr').isVisible(),false);
  assert.equal(await page.innerText('#filename'),'GameRemote-AABB1234.crt');
  assert.equal((await page.textContent('#sha')).replace(/\s/g,''),hash);
  await page.click('#sent');
  await page.waitForSelector('#install');
  assert.equal(await page.locator('#certQR').isVisible(), false);
  assert.equal(await page.locator('#qr').isVisible(), false);
  await page.click('#back');
  await page.click('#sent');
  await page.click('#installed');
  await page.waitForSelector('#qr[src]');
  await page.reload();
  await page.waitForSelector('#qr[src]');
  await page.click('#again');
  await page.click('#skip');
  hash = 'A'.repeat(64);
  await page.reload();
  await page.waitForSelector('#transfer');
  await page.close();
  console.log('OK first setup, export label, fingerprint, remembered CA, new CA');
}

async function run() {
  await checkMath();
  const port = await new Promise(resolve => {
    const probe = net.createServer();
    probe.listen(0, '127.0.0.1', () => {
      const n = probe.address().port;
      probe.close(() => resolve(n));
    });
  });
  const base = 'http://127.0.0.1:' + port;
  const server = spawn(process.env.PYTHON || 'python', [
    'tools/tracking_lab.py','--port',String(port),'--no-browser','--local-only','--opentrack','127.0.0.1:9',
  ], { windowsHide: true, stdio: ['ignore','pipe','inherit'] });
  let browser;
  try {
    await new Promise((resolve,reject) => {
      server.once('exit', () => reject(Error('Lab startup failed')));
      server.once('error',reject);
      server.stdout.on('data', line => { if (String(line).includes('Tracking Lab:')) resolve(); });
    });
    browser = await chromium.launch();
    await checkWizard(browser, base);
    await checkCamera(browser, base);
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(String(e)));
    await page.addInitScript(() => {
      const synth = new EventTarget();
      const local = {lang:'ru-RU',name:'Local RU',localService:true};
      synth.getVoices = () => [{...local,localService:false,name:'Cloud RU'},local];
      window.spoken = [];
      window.holdVoice = true;
      synth.speak = msg => {
        if (msg.voice !== local) throw Error('Non-local speech');
        window.spoken.push(msg.text);
        window.currentLine = msg;
        if (window.failMovement && (msg.text.includes('центральную точку') ||
            (msg.text.includes('правому плечу') && !window.failedRight))) {
          if (msg.text.includes('правому плечу')) window.failedRight = true;
          setTimeout(() => {
            msg.onerror({error:'synthesis-failed'});
            msg.onend(); // stale event after cancellation
          }, 20);
          return;
        }
        if (!window.holdVoice) setTimeout(() => msg.onend(), 20);
      };
      synth.cancel = () => { window.cancelled = true; };
      Object.defineProperty(window, 'speechSynthesis', {value:synth});
      window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
    });
    await page.goto(base);
    await page.waitForSelector('#qr[src]');
    assert.equal((await page.request.get(base+'/model/portrait.jpg')).status(),404);
    assert.equal((await page.request.get(base+'/model/wasm/vision_wasm_internal.wasm')).status(),200);
    await page.evaluate(async () => {
      const {urls} = await (await fetch('/setup')).json();
      const key = new URLSearchParams(new URL(urls.at(-1)).hash.slice(1)).get('pair');
      const open = secret => new Promise(resolve => {
        const ws = new WebSocket('ws://' + location.host + '/stream');
        ws.onopen = () => ws.send(secret);
        ws.onmessage = event => {
          ws.resume = JSON.parse(event.data).resume;
          resolve(ws);
        };
        ws.onclose = e => resolve(e.code);
      });
      if (await open('wrong') !== 4003) throw Error('Wrong key accepted');
      const first = await open(key);
      if (await open(key) !== 4009) throw Error('Second camera accepted');
      await new Promise(resolve => {
        first.onclose = resolve;
        first.close();
      });
      if (await open(key) !== 4003) throw Error('Reused QR accepted');
      const dead = await open(first.resume);
      if (!dead.resume) throw Error('Could not resume the session');
      // The same tab comes back before the server has noticed that its old connection
      // died. It is not "another camera", and the old connection has no say any more.
      const camera = window.camera = await open(first.resume);
      if (!camera.resume) throw Error('The returning tab was refused');
      const shown = new Promise(resolve => { dead.onclose = e => resolve(e.code); });
      dead.send('[]');
      if (await shown !== 4009) throw Error('The old connection was not shown out');
      window.kind = 'normal';
      setInterval(() => {
        if (camera.readyState !== 1) return;
        const target = document.getElementById('target');
        const x = parseFloat(target.style.left || '50') / 100;
        const y = parseFloat(target.style.top || '50') / 100;
        const title = document.getElementById('instruction').textContent;
        const stage = title.match(/Смотрите в центр · (\d) из 6/);
        const pose = [[-8,0,0],[8,0,0],[0,8,0],[0,-8,0],[0,0,-8],[0,0,8]];
        if (window.reclined) {
          pose[0] = [-8,2.3,6.4];
          pose[1] = [8,-6,-5.8];
          pose[2] = [6,8,7];
          pose[3] = [-6,-8,-7];
          pose[5] = [7,-6,8];
        }
        const [yaw,pitch,roll] = window.kind === 'tilt' ? [0,0,15] :
          window.kind === 'right' ? [3,0,0] :
          window.kind === 'edge' ? [-11.02,0,0] :
          window.kind === 'chin' ? [-8,-12,0] :
          window.kind === 'excessRoll' ? [-8,2,12] :
          window.kind === 'still' ? [0,0,0] : stage ? pose[stage[1]-1] :
          title.startsWith('Проверка ·') ? [6,0,0] : [0,0,0];
        const [cy,cp,cr] = [yaw,pitch,roll].map(d => Math.cos(d*Math.PI/180));
        const [sy,sp,sr] = [yaw,pitch,roll].map(d => Math.sin(d*Math.PI/180));
        const matrix = [cy*cr+sy*sp*sr, cp*sr, sy*cr-cy*sp*sr,
          -cy*sr+sy*sp*cr, cp*cr, -sy*sr-cy*sp*cr, -sy*cp, sp, cy*cp];
        const u = .5 + .15*x - .03*y + .005*yaw + .002*roll + (window.kind === 'outside' ? .2 : 0);
        const v = -.1 + .02*x + .08*y + .003*pitch - .001*roll;
        camera.send(JSON.stringify(window.kind === 'lost' ? [] :
          [...matrix, u,v, Number(window.kind !== 'blink'), 30]));
      }, 32);
    });
    console.log('OK server, pairing, single sender');
    const done = () => page.waitForSelector('#field', {state:'hidden',timeout:30000});
    await page.click('#all');
    await page.waitForTimeout(2000);
    assert.match(await page.innerText('#phase'), /1 \/ 5/);
    assert.match(await page.innerText('#hint'), /Голосовая/);
    await page.keyboard.press('Escape');
    assert.ok(await page.evaluate(() => window.cancelled));
    await page.evaluate(() => window.currentLine.onend());
    assert.equal(await page.isVisible('#field'),false);
    await page.uncheck('#voice');
    await page.click('#zero');
    await done();
    await page.click('#turn');
    await done();
    assert.match(await page.innerText('#headResult'), /возврата в центр/);
    await page.click('#train');
    // "Turn left" is not done by turning right, and 3 degrees of it are not "a bit more".
    await page.evaluate(() => { window.kind = 'right'; });
    await page.waitForFunction(() => document.querySelector('#cue').textContent.includes('В другую сторону'));
    await page.evaluate(() => { window.kind = 'edge'; });
    await page.waitForFunction(() => document.querySelector('#cue').textContent.includes('больше 11°'));
    await page.evaluate(() => { window.kind = 'chin'; });
    await page.waitForFunction(() => document.querySelector('#cue').textContent.includes('поднимите подбородок'));
    await page.evaluate(() => { window.kind = 'excessRoll'; });
    await page.waitForFunction(() => document.querySelector('#cue').textContent.includes('крен больше 11°'));
    await page.waitForTimeout(1500);
    assert.match(await page.innerText('#instruction'), /1 из 6/);
    for (const kind of ['lost','blink','tilt','still']) {
      await page.evaluate(k => { window.kind = k; }, kind);
      await page.waitForTimeout(1900);
      assert.match(await page.innerText('#instruction'), /1 из 6/);
      assert.equal(await page.locator('#cursor').isVisible(),false);
    }
    await page.evaluate(() => { window.kind = 'normal'; });
    await page.waitForFunction(() => document.getElementById('instruction').textContent.includes('1 из 9'));
    await page.evaluate(() => { window.kind = 'tilt'; });
    await page.waitForTimeout(1900);
    assert.match(await page.innerText('#instruction'), /1 из 9/);
    await page.evaluate(() => { window.kind = 'normal'; });
    await done();
    console.log('OK pauses on face loss, blink and head motion, nine-point calibration');
    await page.click('#test');
    await done();
    assert.match(await page.innerText('#eyeResult'), /ошибка 0 px.*6 из 6/);
    assert.equal(await page.locator('tbody tr').count(),6);
    const [download] = await Promise.all([page.waitForEvent('download'), page.click('#download')]);
    const report = JSON.parse(require('node:fs').readFileSync(await download.path(), 'utf8'));
    assert.equal(report.gaze.zoneHits,6);
    assert.equal(report.gaze.cellHits,6);
    assert.ok(report.gaze.medianXPx < 1e-6 && report.gaze.medianYPx < 1e-6);
    assert.match(await page.innerText('#eyeResult'), /сетки 3×2 — 6 из 6/);
    assert.equal(await page.locator('thead th').count(), await page.locator('tbody tr:first-child td').count());
    assert.ok(report.movementRejections[0]['Чуть поднимите подбородок'] > 0);
    assert.equal(report.gaze.outside,0);
    assert.ok(report.gaze.baselineMedianPx>100 && report.gaze.medianPx<1e-6);
    assert.ok(report.calibration.limitsDeg.every(v=>Math.abs(v-8)<1e-6));
    assert.ok(report.gaze.points.every(p=>p.inside && Math.abs(p.headDeg[0]-6)<1e-6));
    assert.equal(report.turns.length,8);
    assert.equal(report.gaze.points.length,6);
    console.log('OK head test, export');
    await page.click('#free');
    await page.waitForSelector('#cursor');
    await page.evaluate(() => { window.kind = 'outside'; });
    await page.waitForSelector('#cursor',{state:'hidden'});
    assert.match(await page.innerText('#hint'), /За пределами окна/);
    await page.evaluate(() => { window.kind = 'normal'; });
    await page.waitForSelector('#cursor');
    await page.evaluate(() => { window.kind = 'tilt'; });
    await page.waitForSelector('#cursor',{state:'hidden'});
    await page.evaluate(() => { window.kind = 'normal'; });
    await page.waitForSelector('#cursor');
    await page.keyboard.press('Escape');
    await page.click('#train');
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('tbody tr').count(),6);
    assert.equal(await page.locator('#test').isEnabled(),true);
    await page.click('#free');
    await page.waitForSelector('#cursor');
    assert.equal(await page.locator('#cue').isVisible(),false);
    await page.keyboard.press('Escape');
    assert.equal(await page.evaluate(() => window.spoken.length),1);
    await page.check('#voice');
    await page.evaluate(() => {
      window.holdVoice = false;
      window.spoken = [];
      window.failMovement = window.reclined = true;
    });
    await page.click('#all');
    await page.waitForSelector('#field', {state:'hidden',timeout:90000});
    assert.match(await page.innerText('#headResult'), /возврата в центр/);
    assert.match(await page.innerText('#eyeResult'), /ошибка 0 px.*6 из 6/);
    const spoken = await page.evaluate(() => window.spoken);
    assert.match(spoken[0], /прямо в центр/);
    assert.match(spoken[1], /голову влево/);
    assert.match(spoken[9], /центральную точку/);
    assert.equal(spoken[10], spoken[9]);
    assert.match(spoken[15], /правому плечу/);
    assert.equal(spoken[16], spoken[15]);
    assert.match(spoken[17], /Следите глазами/);
    assert.match(spoken[26], /Проверка взгляда/);
    assert.match(spoken[32], /завершена/);
    assert.equal(await page.isChecked('#voice'),true);
    const [retryDownload] = await Promise.all([page.waitForEvent('download'), page.click('#download')]);
    const retry = JSON.parse(require('node:fs').readFileSync(await retryDownload.path(), 'utf8'));
    assert.deepEqual(retry.speechErrors.map(e => [e.stage,e.step,e.attempt,e.error]), [
      ['movement',1,1,'synthesis-failed'], ['movement',1,2,'synthesis-failed'],
      ['movement',6,1,'synthesis-failed'],
    ]);
    assert.ok(retry.gaze.medianPx < 1e-6);
    console.log('OK reclined turns, nods and shoulder tilt, bounded retry, next voice prompt, diagnostics');
    await page.evaluate(() => { window.holdVoice = true; window.spoken = []; });
    await page.click('#listen');
    await page.waitForFunction(() => window.spoken.length === 2, null, {timeout:16000});
    await page.evaluate(() => window.currentLine.onend());
    assert.equal(await page.isChecked('#voice'),true);
    const [timeoutDownload] = await Promise.all([page.waitForEvent('download'), page.click('#download')]);
    const afterTimeout = JSON.parse(require('node:fs').readFileSync(await timeoutDownload.path(), 'utf8'));
    assert.equal(afterTimeout.speechErrors.at(-1).error,'timeout');
    await page.click('#train');
    await page.evaluate(() => {
      window.currentLine.onerror({error:'interrupted'});
      document.getElementById('cancel').click();
    });
    await page.waitForTimeout(500);
    assert.equal(await page.evaluate(() => window.spoken.length),3);
    assert.equal(await page.isVisible('#field'),false);
    console.log('OK timed out speech, recovered voice, cancelled retry');
    await page.evaluate(() => {
      window.spoken = [];
      window.failMovement = window.holdVoice = false;
      window.kind = 'excessRoll';
    });
    await page.click('#train');
    await page.waitForFunction(() => window.spoken.length === 2);
    await page.waitForTimeout(4000);
    const repeated = await page.evaluate(() => window.spoken);
    assert.equal(repeated.length,2);
    assert.match(repeated[1],/исходную позу/);
    await page.keyboard.press('Escape');
    console.log('OK persistent excessive roll prompts only once on the same step');
    console.log('OK single-click cycle, local speech, wait for speech, mute, cancel');
    await page.setViewportSize({width:1024,height:768});
    await page.waitForFunction(() => document.querySelector('#train').disabled);
    assert.match(await page.innerText('#stale'), /Калибровка сброшена/);
    // A camera that starts again without a word of its stop is a new session all the same.
    const mode = {width:1280,height:720,frameRate:30};
    await page.evaluate(camera => window.camera.send(JSON.stringify({camera})),
      {stage:'ready',initial:mode,selected:mode,trials:[],total:0,result:'default'});
    await page.waitForFunction(() =>
      document.getElementById('message').textContent.startsWith('Смотрите в центр монитора'));
    assert.equal(await page.isVisible('#desk'),true);
    assert.match(await page.innerText('#chosen'),/Исходный режим/);
    await page.evaluate(() => window.camera.close());
    await page.waitForSelector('#setup');
    // Neither the resize nor the lost camera took the measurements away.
    assert.equal(await page.locator('tbody tr').count(),6);
    const [lastDownload] = await Promise.all([page.waitForEvent('download'), page.click('#download')]);
    const last = JSON.parse(require('node:fs').readFileSync(await lastDownload.path(), 'utf8'));
    assert.equal(last.gaze.points.length,6);
    assert.equal(await page.locator('#test').isDisabled(),true);
    const current = await (await page.request.get(base+'/setup')).json();
    await page.waitForSelector('#qr[src$="v='+current.generation+'"]');
    // The kept results are still unsaved work: the page asks before it throws them away.
    page.once('dialog', dialog => dialog.accept());
    await page.click('#shutdown');
    await page.getByText('Сервер трекинга остановлен.', {exact:false}).waitFor();
    assert.deepEqual(errors,[]);
    console.log('OK six unseen targets, live gaze, resize, disconnect, kept results');
  } finally {
    server.kill();
    await browser?.close();
  }
}
run().catch(e => { console.error(e); process.exitCode = 1; });
