// promio engine runner: bundles the renderer once (cached by a hash of src/), points its public/ at
// the project's public folder, and renders stills or a film with the film spec as input props.
// usage (called by the promio CLI):
//   node run.mjs still  <job.json>   job: {publicDir, props, frames:[n...], out:[path...], scale}
//   node run.mjs render <job.json>   job: {publicDir, props, out, concurrency, hw, crf, frames?:[a,b]}
import {bundle} from '@remotion/bundler';
import {renderStill, renderMedia, selectComposition, openBrowser} from '@remotion/renderer';
import fs from 'node:fs'; import path from 'node:path'; import crypto from 'node:crypto'; import os from 'node:os';

const here = path.dirname(new URL(import.meta.url).pathname);
const [cmd, jobPath] = process.argv.slice(2);
const job = JSON.parse(fs.readFileSync(jobPath, 'utf8'));
const t0 = Date.now();
const log = (...a) => console.error(`[${((Date.now() - t0) / 1000).toFixed(1)}s]`, ...a);

const hashDir = (d) => { const h = crypto.createHash('sha1'); const walk = (p) => { for (const f of fs.readdirSync(p).sort()) { const q = path.join(p, f); if (fs.statSync(q).isDirectory()) walk(q); else h.update(q).update(fs.readFileSync(q)); } }; walk(d); return h.digest('hex').slice(0, 12); };

async function serveUrlFor(publicDir) {
  const key = hashDir(path.join(here, 'src'));
  const out = path.join(here, '.bundle', key);
  if (!fs.existsSync(path.join(out, 'index.html'))) {
    log('bundling renderer', key);
    const empty = fs.mkdtempSync(path.join(os.tmpdir(), 'promio-public-'));
    await bundle({entryPoint: path.join(here, 'src/index.ts'), outDir: out, publicDir: empty});
  }
  // the project's own files are served as public/: a symlink, so nothing large is copied
  const pub = path.join(out, 'public');
  try { if (fs.lstatSync(pub).isSymbolicLink() && fs.readlinkSync(pub) === publicDir) return out; fs.rmSync(pub, {recursive: true, force: true}); } catch {}
  fs.symlinkSync(publicDir, pub);
  return out;
}

const serveUrl = await serveUrlFor(path.resolve(job.publicDir));
const inputProps = job.props;
if (cmd === 'still') {
  const browser = await openBrowser('chrome', {chromiumOptions: {gl: 'angle'}});
  const composition = await selectComposition({serveUrl, id: 'film', inputProps, puppeteerInstance: browser});
  for (let i = 0; i < job.frames.length; i++) {
    await renderStill({composition, serveUrl, frame: job.frames[i], output: job.out[i], inputProps, puppeteerInstance: browser, imageFormat: job.out[i].endsWith('.jpg') ? 'jpeg' : 'png', scale: job.scale ?? 1, overwrite: true, chromiumOptions: {gl: 'angle'}});
    log('still', job.frames[i], job.out[i]);
  }
  await browser.close({silent: true});
} else if (cmd === 'render') {
  const composition = await selectComposition({serveUrl, id: 'film', inputProps});
  let last = -1;
  await renderMedia({composition, serveUrl, codec: 'h264', outputLocation: job.out, inputProps, overwrite: true,
    concurrency: job.concurrency ?? null, chromiumOptions: {gl: 'angle'}, imageFormat: 'jpeg', jpegQuality: 92,
    hardwareAcceleration: job.hw ? 'if-possible' : 'disable', ...(job.hw ? {videoBitrate: job.bitrate ?? '36M'} : {crf: job.crf ?? 14}),
    pixelFormat: 'yuv420p', frameRange: job.frames ?? null, scale: job.scale ?? 1, muted: job.muted ?? false,
    onProgress: ({progress, renderedFrames, encodedFrames}) => { const p = Math.floor(progress * 20); if (p !== last) { last = p; log(`render ${Math.round(progress * 100)}% (${renderedFrames} rendered, ${encodedFrames} encoded)`); } }});
  log('wrote', job.out);
} else { console.error('unknown command', cmd); process.exit(2); }
