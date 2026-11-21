// webcap.mjs — frame-exact recording of a web page (the "web" capture adapter).
// Headless Chrome over the DevTools protocol; the page's clock (performance.now, Date.now, requestAnimationFrame,
// setTimeout/setInterval) is replaced by a virtual one that advances exactly one frame per captured frame, so
// animations come out at true speed however long each screenshot takes. Pointer and keys are real CDP input.
//
//   node webcap.mjs SCRIPT OUTDIR      (SCRIPT: one command per line, see run() below)
//
// Coordinates are CSS pixels of the page viewport. Clips get a browser toolbar on top (TOOLBAR px), and the
// pointer track (<clip>.mp4.cursor: "t x y what") is written in clip coordinates (y + TOOLBAR).
import {spawn} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const CHROME = process.env.PROMIO_CHROME || ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium',
  '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser'].find((p) => fs.existsSync(p));
if (!CHROME) { console.error('webcap: no Chrome or Chromium found; set PROMIO_CHROME to its binary'); process.exit(2); }
const [scriptPath, outDir] = process.argv.slice(2);
const lines = fs.readFileSync(scriptPath, 'utf8').split('\n').map((l) => l.trim()).filter((l) => l && !l.startsWith('#'));

// ---------------------------------------------------------------- the virtual clock, injected into every frame
const VT = `(() => { if (window.__vt) return;
  const rp = performance.now.bind(performance), rd = Date.now, rraf = window.requestAnimationFrame.bind(window),
    rcaf = window.cancelAnimationFrame.bind(window), rst = window.setTimeout.bind(window), rct = window.clearTimeout.bind(window),
    rsi = window.setInterval.bind(window), rci = window.clearInterval.bind(window);
  const vt = {on: false, t0: 0, d0: 0, now: 0, id: 1, rafs: new Map(), timers: new Map(), frames: 0};
  window.__vt = vt;
  performance.now = () => vt.on ? vt.now : rp();
  Date.now = () => vt.on ? vt.d0 + (vt.now - vt.t0) : rd();
  window.requestAnimationFrame = (cb) => { if (!vt.on) return rraf(cb); const id = -(vt.id++); vt.rafs.set(id, cb); return id; };
  window.cancelAnimationFrame = (id) => { if (id < 0) vt.rafs.delete(id); else rcaf(id); };
  window.setTimeout = (cb, ms, ...a) => { if (!vt.on || typeof cb !== 'function') return rst(cb, ms, ...a);
    const id = -(vt.id++); vt.timers.set(id, {at: vt.now + Math.max(0, +ms || 0), cb, a}); return id; };
  window.clearTimeout = (id) => { if (id < 0) vt.timers.delete(id); else rct(id); };
  window.setInterval = (cb, ms, ...a) => { if (!vt.on || typeof cb !== 'function') return rsi(cb, ms, ...a);
    const id = -(vt.id++); const p = Math.max(1, +ms || 0); vt.timers.set(id, {at: vt.now + p, cb, a, every: p}); return id; };
  window.clearInterval = (id) => { if (id < 0) vt.timers.delete(id); else rci(id); };
  vt.flush = () => new Promise((r) => rst(r, 0));   // let queued input events run before the next frame
  vt.start = () => { if (vt.on) return; vt.t0 = rp(); vt.now = vt.t0; vt.d0 = rd(); vt.on = true; };
  vt.step = (dt) => {
    const end = vt.now + dt;
    for (let guard = 0; guard < 10000; guard++) {
      let best = null, bid = 0;
      for (const [id, t] of vt.timers) if (t.at <= end && (!best || t.at < best.at)) { best = t; bid = id; }
      if (!best) break;
      vt.now = Math.max(vt.now, best.at);
      if (best.every) best.at += best.every; else vt.timers.delete(bid);
      try { best.cb(...best.a); } catch (e) { console.error(e); }
    }
    vt.now = end;
    const due = [...vt.rafs.values()]; vt.rafs.clear(); vt.frames++;
    for (const cb of due) { try { cb(vt.now); } catch (e) { console.error(e); } }
  };
})();`;

// ---------------------------------------------------------------- DevTools plumbing
let ws, nextId = 1; const pending = new Map(); let session = null;
function send(method, params = {}, sid = session) {
  const id = nextId++;
  ws.send(JSON.stringify({id, method, params, ...(sid ? {sessionId: sid} : {})}));
  return new Promise((res, rej) => pending.set(id, {res, rej, method}));
}
async function launch(w, h) {
  const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'promio-web-'));
  const chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${prof}`, `--window-size=${w},${h}`,
    `--force-device-scale-factor=${SCALE}`, '--hide-scrollbars', '--mute-audio', '--disable-smooth-scrolling', '--enable-unsafe-webgpu', '--no-first-run',
    '--no-default-browser-check', '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
    '--disable-backgrounding-occluded-windows', ...(LANG ? [`--lang=${LANG}`, `--accept-lang=${LANG}`] : []), 'about:blank'], {stdio: ['ignore', 'ignore', 'pipe']});
  const url = await new Promise((res, rej) => {
    let buf = '';
    chrome.stderr.on('data', (d) => { buf += d; const m = buf.match(/ws:\/\/[^\s]+/); if (m) res(m[0]); });
    chrome.on('exit', () => rej(new Error('chrome exited: ' + buf.slice(-800))));
  });
  ws = new WebSocket(url);
  await new Promise((r) => ws.addEventListener('open', r));
  ws.addEventListener('message', (e) => {
    const m = JSON.parse(e.data);
    if (m.id && pending.has(m.id)) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p.rej(new Error(p.method + ': ' + m.error.message)) : p.res(m.result); }
    else if (m.method === 'Runtime.consoleAPICalled' && process.env.WEBCAP_CONSOLE) console.error('[page]', m.params.args.map((a) => a.value ?? a.description).join(' '));
    else if (m.method === 'Runtime.exceptionThrown') console.error('[page exception]', m.params.exceptionDetails?.exception?.description?.slice(0, 300));
  });
  const {targetId} = await send('Target.createTarget', {url: 'about:blank'}, null);
  ({sessionId: session} = await send('Target.attachToTarget', {targetId, flatten: true}, null));
  // headless windows lose some height to an invisible frame: grow the window until the viewport is exactly w×h
  const {windowId, bounds} = await send('Browser.getWindowForTarget', {targetId}, null);
  const r = await send('Runtime.evaluate', {expression: '[innerWidth, innerHeight]', returnByValue: true});
  const [iw, ih] = r.result.value;
  await send('Browser.setWindowBounds', {windowId, bounds: {width: bounds.width + w - iw, height: bounds.height + h - ih}}, null);
  if (LANG) await send('Emulation.setLocaleOverride', {locale: LANG}).catch(() => {});
  return {chrome, prof};
}
const evaluate = async (expr) => {
  const r = await send('Runtime.evaluate', {expression: expr, awaitPromise: true, returnByValue: true});
  if (r.exceptionDetails) throw new Error('page: ' + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
  return r.result.value;
};
// every same-origin frame's clock, top first
const ALL = `[window, ...Array.from(document.querySelectorAll('iframe')).map(f => { try { return f.contentWindow.__vt ? f.contentWindow : null } catch (e) { return null } }).filter(Boolean)]`;

// ---------------------------------------------------------------- the take
const LANG = process.env.WEBCAP_LANG || '';
const FPS = +(process.env.WEBCAP_FPS || 60), DT = 1000 / FPS;
let W = 1440, H = 852, SCALE = 2, TOOLBAR = +(process.env.WEBCAP_TOOLBAR || 48);
let rec = null;            // {ffmpeg, cursor: [], name, frame}
let ptr = [W / 2, H - 20], buttons = 0, scrollY = 0;
const ease = (k) => k * k * k * (10 + k * (6 * k - 15));   // minimum jerk

async function mouse(type, x, y, extra = {}) {
  await send('Input.dispatchMouseEvent', {type, x, y, buttons, button: extra.button ?? (type === 'mouseMoved' ? (buttons ? 'left' : 'none') : 'left'), clickCount: extra.clickCount ?? 0, ...extra});
}
function mark(what) { if (rec) rec.cursor.push([rec.frame / FPS, ptr[0], ptr[1] + TOOLBAR, what]); }

async function frame() {
  // one frame of page time, then the picture
  await evaluate(`Promise.all(${ALL}.map(w => w.__vt.flush()))`);
  await evaluate(`${ALL}.forEach(w => w.__vt.step(${DT}))`);
  if (!rec) return;
  const shot = await send('Page.captureScreenshot', {format: 'png', captureBeyondViewport: false, optimizeForSpeed: true});
  const buf = Buffer.from(shot.data, 'base64');
  if (!rec.ffmpeg.stdin.write(buf)) await new Promise((r) => rec.ffmpeg.stdin.once('drain', r));
  if (rec.cursor.length === 0 || rec.cursor.at(-1)[0] < rec.frame / FPS) rec.cursor.push([rec.frame / FPS, ptr[0], ptr[1] + TOOLBAR, buttons ? 'drag' : 'move']);
  rec.frame++;
}
async function frames(ms, each) {
  const n = Math.max(1, Math.round(ms / DT));
  for (let i = 1; i <= n; i++) { if (each) await each(i / n); await frame(); }
}
async function glideAlong(pts, ms) {
  // arc-length parametrised polyline, minimum-jerk timing
  const seg = []; let L = 0;
  for (let i = 1; i < pts.length; i++) { const d = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); seg.push(d); L += d; }
  await frames(ms, async (k) => {
    let s = ease(k) * L, i = 0;
    while (i < seg.length - 1 && s > seg[i]) { s -= seg[i]; i++; }
    const f = seg[i] ? Math.min(1, s / seg[i]) : 1;
    ptr = [pts[i][0] + (pts[i + 1][0] - pts[i][0]) * f, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * f];
    await mouse('mouseMoved', ptr[0], ptr[1]);
  });
}
function bowed(x0, y0, x1, y1, bow) {
  const dx = x1 - x0, dy = y1 - y0, out = [];
  for (let k = 0; k <= 24; k++) { const t = k / 24, b = 4 * t * (1 - t) * bow; out.push([x0 + dx * t - dy * b, y0 + dy * t + dx * b]); }
  return out;
}
function startRecording(file) {
  const name = path.basename(file, '.mp4');
  const toolbar = path.join(outDir, 'toolbar.png');
  const args = ['-v', 'error', '-y', '-f', 'image2pipe', '-framerate', String(FPS), '-i', '-'];
  let vf = [];
  if (TOOLBAR && fs.existsSync(toolbar)) { args.push('-i', toolbar); vf = ['-filter_complex', `[0:v]pad=iw:ih+${TOOLBAR * SCALE}:0:${TOOLBAR * SCALE}[p];[p][1:v]overlay=0:0`]; }
  args.push(...vf, '-c:v', 'libx264', '-preset', 'fast', '-crf', '9', '-pix_fmt', 'yuv444p', '-r', String(FPS), file);
  rec = {ffmpeg: spawn('ffmpeg', args, {stdio: ['pipe', 'inherit', 'inherit']}), cursor: [], name, frame: 0, file};
}
async function stopRecording() {
  const r = rec; rec = null;
  r.ffmpeg.stdin.end();
  await new Promise((res) => r.ffmpeg.on('exit', res));
  fs.writeFileSync(r.file + '.cursor', r.cursor.map(([t, x, y, w]) => `${t.toFixed(4)} ${x.toFixed(1)} ${y.toFixed(1)} ${w}`).join('\n') + '\n');
  console.log(`recorded ${r.file} (${r.frame} frames)`);
}

async function run() {
  let chrome = null, prof = null;
  const t0 = Date.now();
  for (const raw of lines) {
    const [cmd, ...a] = raw.split(/\s+/); const n = a.map(Number);
    const rest = raw.slice(cmd.length).trim();
    switch (cmd) {
      case 'viewport': W = n[0]; H = n[1]; SCALE = n[2] || 2; break;      // before goto
      case 'goto': {
        if (!chrome) {
          ({chrome, prof} = await launch(W, H));
          await send('Page.enable'); await send('Runtime.enable');
          await send('Page.addScriptToEvaluateOnNewDocument', {source: VT});
          for (const kv of (process.env.WEBCAP_STORAGE || '').split(',').filter(Boolean)) void kv;
        }
        await send('Page.navigate', {url: a[0]});
        await new Promise((r) => setTimeout(r, 300));
        await evaluate(`new Promise(r => document.readyState === 'complete' ? r() : addEventListener('load', () => r()))`);
        break;
      }
      case 'eval': console.log('eval →', JSON.stringify(await evaluate(rest))); break;
      case 'until': {     // real-time wait (before the clock starts) for a JS condition
        const deadline = Date.now() + 60000;
        while (!(await evaluate(rest).catch(() => false))) { if (Date.now() > deadline) throw new Error('until timed out: ' + rest); await new Promise((r) => setTimeout(r, 200)); }
        break;
      }
      case 'sleep': await new Promise((r) => setTimeout(r, n[0])); break;   // real time
      case 'clock': await evaluate(`${ALL}.forEach(w => w.__vt.start())`); break;  // from here on page time is virtual
      case 'scrollto': scrollY = n[0]; await evaluate(`scrollTo({top: ${scrollY}, behavior: 'instant'})`); break;
      case 'record': if (a[0] === 'stop') await stopRecording(); else startRecording(a[0]); break;
      case 'shot': { const s = await send('Page.captureScreenshot', {format: 'png'}); fs.writeFileSync(path.join(outDir, a[0] + '.png'), Buffer.from(s.data, 'base64')); break; }
      case 'wait': await frames(n[0]); break;
      case 'move': ptr = [n[0], n[1]]; await mouse('mouseMoved', ptr[0], ptr[1]); break;
      case 'glide': await glideAlong(bowed(ptr[0], ptr[1], n[0], n[1], a[3] !== undefined ? n[3] : 0.06), n[2]); break;
      case 'click': ptr = [n[0], n[1]];
        buttons = 1; await mouse('mousePressed', ptr[0], ptr[1], {clickCount: 1}); mark('click');
        buttons = 0; await mouse('mouseReleased', ptr[0], ptr[1], {clickCount: 1}); break;
      case 'dclick': ptr = [n[0], n[1]];
        for (const c of [1, 2]) { buttons = 1; await mouse('mousePressed', ptr[0], ptr[1], {clickCount: c}); if (c === 1) mark('click'); buttons = 0; await mouse('mouseReleased', ptr[0], ptr[1], {clickCount: c}); if (c === 1) await frame(); }
        break;
      case 'rclick': ptr = [n[0], n[1]];
        await mouse('mousePressed', ptr[0], ptr[1], {clickCount: 1, button: 'right', buttons: 2}); await mouse('mouseReleased', ptr[0], ptr[1], {clickCount: 1, button: 'right', buttons: 0}); break;
      case 'down': ptr = [n[0], n[1]]; buttons = 1; await mouse('mousePressed', ptr[0], ptr[1], {clickCount: 1}); mark('down'); break;
      case 'up': ptr = [n[0], n[1]]; buttons = 0; await mouse('mouseReleased', ptr[0], ptr[1], {clickCount: 1}); mark('up'); break;
      case 'dragpath': { const pts = [ptr]; for (let i = 1; i + 1 < n.length; i += 2) pts.push([n[i], n[i + 1]]); await glideAlong(pts, n[0]); break; }
      case 'scroll': {    // wheel over (x, y): dy CSS px spread over ms with an ease-out flick
        const [x, y, dy, ms] = n; ptr = [x, y]; let done = 0;
        await frames(ms, async (k) => { const want = dy * (1 - Math.pow(1 - k, 3)); const d = want - done; done = want;
          if (Math.abs(d) > 0.01) await mouse('mouseWheel', x, y, {deltaX: 0, deltaY: d, button: 'none'}); });
        break;
      }
      case 'pagescroll': {   // the page itself scrolls to y over ms (minimum jerk)
        const [y1, ms] = n; const y0 = scrollY;
        await frames(ms, async (k) => { scrollY = y0 + (y1 - y0) * ease(k); await evaluate(`scrollTo({top: ${scrollY.toFixed(2)}, behavior: 'instant'})`); });
        break;
      }
      case 'key': { const [mods, key] = a[0].includes('-') ? [a[0].split('-').slice(0, -1), a[0].split('-').at(-1)] : [[], a[0]];
        const m = (mods.includes('cmd') ? 4 : 0) | (mods.includes('shift') ? 8 : 0) | (mods.includes('alt') ? 1 : 0) | (mods.includes('ctrl') ? 2 : 0);
        const named = {enter: ['Enter', 13, '\r'], escape: ['Escape', 27, ''], tab: ['Tab', 9, ''], backspace: ['Backspace', 8, ''], down: ['ArrowDown', 40, ''], up: ['ArrowUp', 38, '']}[key];
        const k = named ? named[0] : key, code = named ? named[1] : key.toUpperCase().charCodeAt(0), text = named ? named[2] : (m & 4 ? '' : key);
        await send('Input.dispatchKeyEvent', {type: text ? 'keyDown' : 'rawKeyDown', key: k, windowsVirtualKeyCode: code, modifiers: m, text, commands: m & 4 && key.length === 1 ? [] : undefined});
        await send('Input.dispatchKeyEvent', {type: 'keyUp', key: k, windowsVirtualKeyCode: code, modifiers: m});
        mark('key'); break;
      }
      case 'typing': { const ms = n[0]; const text = rest.slice(a[0].length).trim();
        for (const ch of text) { await send('Input.insertText', {text: ch}); mark('key'); await frames(ms); } break; }
      case 'quit': break;
      default: throw new Error('unknown step: ' + raw);
    }
  }
  if (rec) await stopRecording();
  console.log(`done in ${((Date.now() - t0) / 1000).toFixed(0)}s`);
  try { ws.close(); } catch {}
  if (chrome) chrome.kill('SIGKILL');
  if (prof) fs.rmSync(prof, {recursive: true, force: true});
}
run().catch((e) => { console.error('webcap: ' + e.message); process.exit(1); });
