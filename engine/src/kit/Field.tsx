// The backdrop, after the reference board (2026-11-18): a photograph blurred until only its light and
// colour masses are left, drifting slowly; over it a grid of Markdown characters chosen by how dark
// each cell is (dense marks in the shadows, nothing in the brightest light) — our version of the
// character mosaic, made of the syntax the app is about; then a still, fine grain.
// Drawn on one canvas per frame, so the characters change as the field drifts under them.
import React, {useLayoutEffect, useMemo, useRef, useState} from 'react';
import {continueRender, delayRender, staticFile} from 'remotion';
import {W, H} from './theme';

export type FieldSpec = {
  photo: string;              // film/public/photo/blur/<photo>.jpg
  tint?: string;              // duotone: the field recoloured to this hue (keeps its light and dark)
  tintAmount?: number;        // 0..1, default 1 when tint is set
  mosaic?: number;            // overall strength of the characters, 0..1 (default 1)
  mask?: 'low' | 'high' | 'left' | 'right' | 'all';  // where the characters gather (default low)
  drift?: [number, number];   // direction of the slow drift, px over the film
  exposure?: number;          // brightness of the field (default 1)
  shade?: string;             // the colour the lower frame sinks into (multiply), default a dusk blue
  glyphs?: string;            // the characters of the halftone, dark → light (default Markdown's "#>*+=~-·")
};

// Dark → light. The brightest cells stay empty.
const RAMP0 = ['#', '>', '*', '+', '=', '~', '-', '·'];
const ramp = (spec: FieldSpec) => (spec.glyphs ? [...spec.glyphs] : RAMP0);
const CELL = 13;
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((v) => (v + 0.5) / 16 - 0.5);

const load = (src: string) => new Promise<HTMLImageElement>((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = src; });

type Rect = {x: number; y: number; w: number; h: number};
type Prepared = {photo: HTMLCanvasElement; lum: Float32Array; lw: number; lh: number; atlas: HTMLCanvasElement; grain: CanvasPattern | null; grainImg: HTMLImageElement};
const LUM = 4; // the luminance map is the mid image at 1/LUM resolution

// Everything that does not change from frame to frame is prepared once per tab: the graded photo
// (with its filter baked in), a luminance map of the lightly blurred copy (so no pixels are read back
// from the GPU per frame), and an atlas of the marks, softened once.
const prepare = (photo: HTMLImageElement, mid: HTMLImageElement, grainImg: HTMLImageElement, spec: FieldSpec): Prepared => {
  const pc = document.createElement('canvas'); pc.width = photo.naturalWidth; pc.height = photo.naturalHeight;
  const pg = pc.getContext('2d')!; pg.filter = `brightness(${spec.exposure ?? 1}) saturate(1.12)`; pg.drawImage(photo, 0, 0);
  const lw = Math.round(mid.naturalWidth / LUM), lh = Math.round(mid.naturalHeight / LUM);
  const mc = document.createElement('canvas'); mc.width = lw; mc.height = lh;
  const mg = mc.getContext('2d', {willReadFrequently: true})!; mg.filter = `brightness(${spec.exposure ?? 1})`; mg.drawImage(mid, 0, 0, lw, lh);
  const d = mg.getImageData(0, 0, lw, lh).data; const lum = new Float32Array(lw * lh);
  for (let i = 0; i < lw * lh; i++) lum[i] = (0.299 * d[i * 4] + 0.587 * d[i * 4 + 1] + 0.114 * d[i * 4 + 2]) / 255;
  const RAMP = ramp(spec);
  const atlas = document.createElement('canvas'); atlas.width = CELL * RAMP.length; atlas.height = CELL;
  const ag = atlas.getContext('2d')!;
  ag.font = `400 ${Math.round(CELL * 0.85)}px 'Geist Mono Variable', ui-monospace, monospace`;
  ag.textAlign = 'center'; ag.textBaseline = 'middle'; ag.filter = 'blur(0.3px)'; ag.fillStyle = '#ffffff';
  RAMP.forEach((ch, i) => ag.fillText(ch, i * CELL + CELL / 2, CELL / 2 + 0.5));
  return {photo: pc, lum, lw, lh, atlas, grain: null, grainImg};
};

export const Field: React.FC<{spec: FieldSpec; t: number; dur: number; keep?: Rect[]}> = ({spec, t, dur, keep = []}) => {
  const ref = useRef<HTMLCanvasElement>(null);
  const [prep, setPrep] = useState<Prepared | null>(null);
  const [handle] = useState(() => delayRender('field images'));
  useLayoutEffect(() => {
    Promise.all([load(staticFile(`photo/blur/${spec.photo}.jpg`)), load(staticFile(`photo/mid/${spec.photo}.jpg`)), load(staticFile('grain.png'))])
      .then(([photo, mid, grain]) => document.fonts.ready.then(() => { setPrep(prepare(photo, mid, grain, spec)); continueRender(handle); }))
      .catch(() => continueRender(handle));
  }, [spec.photo, spec.glyphs, handle]);
  // which cells stay clear of the window and the caption: fixed for the film
  const cols = Math.ceil(W / CELL), rows = Math.ceil(H / CELL);
  const room = useMemo(() => {
    const out = new Float32Array(cols * rows);
    for (let r = 0; r < rows; r++) for (let q = 0; q < cols; q++) {
      const x = q * CELL + CELL / 2, y = r * CELL + CELL / 2;
      const d = keep.reduce((m, k) => Math.min(m, Math.hypot(Math.max(k.x - x, 0, x - k.x - k.w), Math.max(k.y - y, 0, y - k.y - k.h))), 1e9);
      out[r * cols + q] = smooth01((d - 24) / 200);
    }
    return out;
  }, [JSON.stringify(keep), cols, rows]);

  useLayoutEffect(() => {
    const c = ref.current; if (!c || !prep) return;
    const g = c.getContext('2d')!;
    const k = dur > 0 ? t / dur : 0;
    // the photograph, slowly drifting and breathing
    const [dx, dy] = spec.drift ?? [-120, -30];
    const s = 1.0 + 0.05 * k;
    const pw = W * 1.25 * s, ph = H * 1.25 * s;
    const ox = (W - pw) / 2 + dx * (k - 0.5), oy = (H - ph) / 2 + dy * (k - 0.5);
    g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1;
    g.drawImage(prep.photo, ox, oy, pw, ph);
    if (spec.tint) {
      g.save(); g.globalCompositeOperation = 'color'; g.globalAlpha = spec.tintAmount ?? 1; g.fillStyle = spec.tint; g.fillRect(0, 0, W, H); g.restore();
    }
    // the characters: each cell reads the luminance map under it (same transform as the photo)
    const strength = spec.mosaic ?? 1;
    const RAMP = ramp(spec);
    const mask = spec.mask ?? 'low';
    const sx = prep.lw / pw, sy = prep.lh / ph;
    for (let r = 0; r < rows; r++) for (let q = 0; q < cols; q++) {
      const rm = room[r * cols + q]; if (rm <= 0.01) continue;
      const u = q / cols, v = r / rows;
      const region = mask === 'all' ? 1 : mask === 'low' ? smooth01((v - 0.4) / 0.45) : mask === 'high' ? smooth01((0.65 - v) / 0.4)
        : mask === 'left' ? smooth01((0.55 - u) / 0.35) : smooth01((u - 0.45) / 0.35);
      if (region <= 0.01) continue;
      const x = q * CELL + CELL / 2, y = r * CELL + CELL / 2;
      const lx = Math.min(prep.lw - 1, Math.max(0, Math.round((x - ox) * sx))), ly = Math.min(prep.lh - 1, Math.max(0, Math.round((y - oy) * sy)));
      const L = prep.lum[ly * prep.lw + lx];
      const dark = 0.35 + 0.65 * smooth01((0.85 - L) / 0.4);       // strongest in shadow, still faintly in the mid-tones
      // patches: a slow value noise lets the marks gather and thin out like ink, never an even tiling
      const patch = smooth01((vnoise(q / 16 + t * 0.03, r / 16) - 0.28) / 0.45);
      const m = region * dark * rm * patch;
      if (m <= 0.03) continue;
      // continuous tone → one of eight marks, with a 4×4 ordered dither between steps so no stripes form
      const idx = Math.min(RAMP.length - 1, Math.max(0, Math.floor(Math.min(0.999, Math.max(0, L / 0.95)) * RAMP.length + BAYER[(r % 4) * 4 + (q % 4)] * 1.2)));
      g.globalAlpha = strength * m * (idx === 0 ? 0.13 : 0.2) * (0.7 + 0.6 * hash(q, r));
      g.drawImage(prep.atlas, idx * CELL, 0, CELL, CELL, q * CELL, r * CELL, CELL, CELL);
    }
    g.globalAlpha = 1;
    // weight in the lower part of the frame: the window and the caption sit on it
    g.save(); g.globalCompositeOperation = 'multiply'; g.globalAlpha = 0.16;
    const lg = g.createLinearGradient(0, H * 0.55, 0, H); lg.addColorStop(0, 'rgba(255,255,255,1)'); lg.addColorStop(1, spec.shade ?? '#4A5672');
    g.fillStyle = lg; g.fillRect(0, 0, W, H); g.restore();
    // a still, fine grain over everything
    if (!prep.grain) prep.grain = g.createPattern(prep.grainImg, 'repeat');
    g.save(); g.globalCompositeOperation = 'overlay'; g.globalAlpha = 0.85;
    g.fillStyle = prep.grain!; g.fillRect(0, 0, W, H); g.restore();
  });
  return <canvas ref={ref} width={W} height={H} style={{position: 'absolute', inset: 0, width: W, height: H}} />;
};
const hash = (x: number, y: number) => { const h = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return h - Math.floor(h); };
const vnoise = (x: number, y: number) => {
  const xi = Math.floor(x), yi = Math.floor(y), xf = x - xi, yf = y - yi;
  const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf);
  const a = hash(xi, yi), b = hash(xi + 1, yi), c = hash(xi, yi + 1), d = hash(xi + 1, yi + 1);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
};
const smooth01 = (x: number) => { const k = Math.min(1, Math.max(0, x)); return k * k * (3 - 2 * k); };
