// The camera: a point of the window it looks at and a zoom, chasing its keys on a critically damped
// spring — it leaves gently, travels, and settles without a bounce, like a hand on a fluid head.
import {Film, Key, Tracks, shotAt, clipTime, pointer} from './spec';
import {W, H, clamp} from './theme';

export type Pose = {x: number; y: number; z: number};
const SUB = 4; // integration steps per frame

export const cameraPath = (film: Film, tracks: Tracks, FPS: number): Pose[] => {
  const [ww, wh] = film.win;
  const n = Math.ceil(film.dur * FPS) + 1;
  const keys = [...film.cam].sort((a, b) => a.t - b.t);
  const first = keys[0] ?? {t: 0};
  let p = {x: first.x ?? ww / 2, y: first.y ?? wh / 2, z: Math.log(first.z ?? 1)};
  let v = {x: 0, y: 0, z: 0};
  let cur: Required<Pick<Key, 'x' | 'y' | 'z'>> & Key = {t: 0, x: p.x, y: p.y, z: first.z ?? 1};
  const out: Pose[] = [];
  let ki = 0;
  for (let f = 0; f < n; f++) {
    for (let s = 0; s < SUB; s++) {
      const t = (f + s / SUB) / FPS;
      while (ki < keys.length && keys[ki].t <= t) { const k = keys[ki++]; cur = {...cur, follow: undefined, w: undefined, ...k, x: k.x ?? cur.x, y: k.y ?? cur.y, z: k.z ?? cur.z}; }
      let tx = cur.x, ty = cur.y;
      if (cur.follow) {
        const sh = shotAt(film, t);
        const c = pointer(tracks[sh.clip], clipTime(sh, t));
        const amt = cur.follow === true ? 1 : cur.follow;
        if (c) { tx = tx + (c.x - tx) * amt; ty = ty + (c.y - ty) * amt; }
      }
      const w = cur.w ?? 5.2, dt = 1 / FPS / SUB;
      const step = (pos: number, vel: number, target: number): [number, number] => {
        const a = -2 * w * vel - w * w * (pos - target);
        const nv = vel + a * dt;
        return [pos + nv * dt, nv];
      };
      [p.x, v.x] = step(p.x, v.x, tx); [p.y, v.y] = step(p.y, v.y, ty); [p.z, v.z] = step(p.z, v.z, Math.log(cur.z));
    }
    out.push({x: p.x, y: p.y, z: Math.exp(p.z)});
  }
  return out;
};

// The frame: a fixed rounded rectangle on the 1920×1080 canvas with the backdrop all round it and room
// for one line of type underneath. The window fills it at zoom 1; zooming happens inside it, so the
// composition never changes — only what the frame is looking at.
export const frameRect = (win: [number, number]) => {
  const s0 = Math.min(1460 / win[0], 860 / win[1]);
  const w = win[0] * s0, h = win[1] * s0;
  return {x: (W - w) / 2, y: 36, w, h, s0};
};
// The window's scale and offset inside the frame for a pose: the looked-at point comes to the centre,
// clamped so the frame is always full of window.
// The camera moves the whole stage, like a camera pushing in on a desk: the window is always whole
// inside its frame, and when the camera comes closer the window's edges leave the picture, never the
// frame cropping the window's own content. Returns the stage's scale and translation (screen = p·S + T).
export const stage = (pose: Pose, win: [number, number]) => {
  const fr = frameRect(win);
  const S = 1 + (Math.max(1, pose.z) - 1) * 0.6;  // specs write z as before the frame existed; on the whole stage a push-in needs less
  const cx = W / 2, cy = fr.y + fr.h / 2;          // the pivot: the frame's centre stays put at z 1
  let fx = fr.x + pose.x * fr.s0, fy = fr.y + pose.y * fr.s0;   // the looked-at point, in stage pixels
  // keep the view on the frame: a little backdrop may show beyond the window's edge, not a field of it
  const m = 28;
  const keep = (f: number, lo: number, hi: number, before: number, after: number) =>
    hi - lo <= before + after ? lo + (hi - lo) * before / (before + after) : clamp(f, lo + before, hi - after);
  fx = keep(fx, fr.x - m, fr.x + fr.w + m, cx / S, (W - cx) / S);
  fy = keep(fy, fr.y - m, fr.y + fr.h + m, cy / S, (H - cy) / S);
  if (S <= 1.001) { fx = cx; fy = cy; }
  return {S, tx: cx - fx * S, ty: cy - fy * S};
};

export const place = (pose: Pose, win: [number, number]) => {
  const [ww, wh] = win;
  const fr = frameRect(win);
  const s = fr.s0 * (1 + (Math.max(1, pose.z) - 1) * 0.6); // specs write z as before the frame existed; inside it a push-in needs less
  const fit = (size: number, view: number, focus: number) => clamp(view / 2 - focus * s, view - size * s, 0);
  return {s, left: fit(ww, fr.w, pose.x), top: fit(wh, fr.h, pose.y)};
};
