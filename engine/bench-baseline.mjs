// The comparison in the README: the same bundle and film rendered by plain Remotion (renderMedia with its defaults:
// one pass, default concurrency, x264). Run `promio render FILM` once first (it builds the bundle), then:
//   node bench-baseline.mjs PROJECT_DIR FILM OUT.mp4      (expects the project layout film/public, film/src/films, film/src/tracks)
import {renderMedia, selectComposition} from '@remotion/renderer';
import fs from 'node:fs'; import path from 'node:path';
const [studio, film, out] = process.argv.slice(2);
const here = path.dirname(new URL(import.meta.url).pathname);
const serveUrl = path.join(here, '.bundle', fs.readdirSync(path.join(here, '.bundle')).filter(d => fs.existsSync(path.join(here, '.bundle', d, 'index.html'))).sort((a, b) => fs.statSync(path.join(here, '.bundle', b)).mtimeMs - fs.statSync(path.join(here, '.bundle', a)).mtimeMs)[0]);
const pub = path.join(serveUrl, 'public'); try { fs.rmSync(pub, {recursive: true, force: true}); } catch {} fs.symlinkSync(path.join(studio, 'film/public'), pub);
const spec = JSON.parse(fs.readFileSync(path.join(studio, `film/src/films/${film}.json`)));
const tracksP = path.join(studio, `film/src/tracks/${film}.json`);
const conf = JSON.parse(fs.readFileSync(path.join(studio, 'promio.json')));
const inputProps = {film: spec, tracks: fs.existsSync(tracksP) ? JSON.parse(fs.readFileSync(tracksP)) : {}, brand: conf.brand};
const t0 = Date.now();
const composition = await selectComposition({serveUrl, id: 'film', inputProps});
await renderMedia({composition, serveUrl, codec: 'h264', outputLocation: out, inputProps, overwrite: true, chromiumOptions: {gl: 'angle'}});
console.log(`baseline ${((Date.now() - t0) / 1000).toFixed(1)}s`);
