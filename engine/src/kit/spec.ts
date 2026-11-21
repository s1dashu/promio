// A film is data: which clip plays in the window when, where the camera looks, what the captions say.
// Times are film seconds. Window coordinates are the app's own points (as in the recording script).
export type Shot = {clip: string; start: number; from: number; speed?: number; cursor?: boolean; files?: string[]}; // files: names shown on the cards a `filedrag` carries
export type Key = {t: number; z?: number; x?: number; y?: number; follow?: boolean | number; w?: number};
export type Caption = {t0: number; t1: number; text: string; at?: 'bottom' | 'top'};
// A measured number, set large: value '5.1', unit 'ms', label 'per frame, typing'. x/y: centre on the 1920×1080 frame.
export type Stat = {t0: number; t1: number; value: string; unit?: string; label: string; x?: number; y?: number};
export type Film = {
  id: string; dur: number; fps?: number; tone?: 'paper' | 'ink'; palette?: string; field?: import('./Field').FieldSpec; win: [number, number];
  shots: Shot[]; cam: Key[]; captions: Caption[]; stats?: Stat[]; music?: string; musicFrom?: number; musicFade?: boolean; // musicFade false: the track is already mixed and faded
  open?: {t1: number; kicker?: string};          // the name plate over the first seconds
  end: {t0: number; line: string; sub?: string};  // the closing card
};
export type Track = [number, number, number, string][]; // t, x, y, what
export type Tracks = Record<string, Track>;

export const shotAt = (film: Film, t: number) => { let s = film.shots[0]; for (const x of film.shots) if (x.start <= t) s = x; return s; };
export const clipTime = (s: Shot, t: number) => s.from + (t - s.start) * (s.speed ?? 1);

// Pointer position on a track at clip time tc, and whether the button is down.
export const pointer = (tr: Track | undefined, tc: number) => {
  if (!tr || !tr.length) return null;
  let lo = 0, hi = tr.length - 1;
  while (lo < hi) { const m = (lo + hi + 1) >> 1; if (tr[m][0] <= tc) lo = m; else hi = m - 1; }
  const a = tr[lo], b = tr[Math.min(lo + 1, tr.length - 1)];
  const k = b[0] > a[0] ? Math.min(1, Math.max(0, (tc - a[0]) / (b[0] - a[0]))) : 0;
  let down = false, since = 1e9, files = false;
  if (tr[lo][0] <= tc && tr[lo][3] === 'filedrag') files = true;
  for (let i = lo; i >= 0 && tc - tr[i][0] < 30; i--) {
    const w = tr[i][3];
    if (w === 'drag' || w === 'down') { down = true; break; }
    if (w === 'up') break;
    if (w === 'click') { since = tc - tr[i][0]; break; }
  }
  return {x: a[1] + (b[1] - a[1]) * k, y: a[2] + (b[2] - a[2]) * k, down: down || since < 0.11, click: since, files};
};

// Who the film is for: set once per project (promio.json "brand"), passed in with the film.
export type Brand = {name: string; icon?: string; endSub?: string};
