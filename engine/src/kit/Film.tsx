// Renders a Film spec: the app window in a fixed frame on a field of colour, a camera that follows
// the work inside the frame, a pointer drawn from the recorded track, one line of type under the
// frame, and the closing card.
import React, {useMemo} from 'react';
import {AbsoluteFill, Audio, Img, OffthreadVideo, Sequence, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import {Film, Tracks, Brand, shotAt, clipTime, pointer} from './spec';
import {cameraPath, place, stage, frameRect} from './camera';
import {Field, FieldSpec} from './Field';
import {W, H, palettes, Palette, sans, mono, display, ramp, smooth, clamp, lerp} from './theme';

const XF_S = 7 / 60; // seconds of dissolve where one clip hands over to the next

// The backdrop: a wash in one family of colour with three soft lights that drift a little — or a
// picture blurred until only its colour is left. Colours are mixed in OKLab so no grey band forms
// between them, and a coarse, still grain sits on top: matte, like frosted glass or paper, and it
// hides banding without costing the encoder a new noise field every frame.
const Backdrop: React.FC<{p: Palette; t: number}> = ({p, t}) => {
  const light = (i: number, cx: number, cy: number, r: number, a: number) => {
    const x = cx + Math.sin(t * 0.21 + i * 2.1) * 90, y = cy + Math.cos(t * 0.17 + i * 1.3) * 60;
    return <div key={i} style={{position: 'absolute', left: x - r, top: y - r, width: 2 * r, height: 2 * r, borderRadius: r, background: `radial-gradient(closest-side in oklab, ${p.lights[i]}, transparent)`, opacity: a, filter: 'blur(60px)'}} />;
  };
  return (
    <AbsoluteFill style={{background: `linear-gradient(168deg in oklab, ${p.wash[0]} 0%, ${p.wash[1]} 48%, ${p.wash[2]} 100%)`, overflow: 'hidden'}}>
      {p.image
        ? <Img src={staticFile(p.image)} style={{position: 'absolute', left: -160 + Math.sin(t * 0.15) * 24, top: -120, width: W + 320, height: H + 240, objectFit: 'cover', filter: 'blur(70px) saturate(0.72) brightness(0.96)'}} />
        : <>{light(0, 420, 120, 820, p.dark ? 0.55 : 0.9)}{light(1, 1560, 330, 700, p.dark ? 0.5 : 0.75)}{light(2, 1050, 1120, 860, p.dark ? 0.45 : 0.7)}</>}
      <AbsoluteFill style={{background: `linear-gradient(180deg, transparent 60%, rgba(0,0,0,${p.shade ?? 0.3}) 100%)`}} />
      <AbsoluteFill style={{background: 'radial-gradient(120% 90% at 50% 40%, transparent 55%, rgba(0,0,0,.10) 100%)'}} />
    </AbsoluteFill>
  );
};

// Grain: one fixed field of coarse noise (rendered at half size, so each speck is about 2 px).
const Grain: React.FC<{amount?: number}> = ({amount = 0.07}) => (
  <AbsoluteFill style={{mixBlendMode: 'soft-light', opacity: amount, pointerEvents: 'none'}}>
    <svg width={W / 2} height={H / 2} style={{transform: 'scale(2)', transformOrigin: '0 0'}}>
      <filter id="g"><feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves="3" seed={11} /><feColorMatrix type="saturate" values="0" /><feComponentTransfer><feFuncR type="linear" slope="2.2" intercept="-0.6" /><feFuncG type="linear" slope="2.2" intercept="-0.6" /><feFuncB type="linear" slope="2.2" intercept="-0.6" /></feComponentTransfer></filter>
      <rect width={W / 2} height={H / 2} filter="url(#g)" />
    </svg>
  </AbsoluteFill>
);

const Lights: React.FC = () => (
  <>{['#FF5F57', '#FEBC2E', '#28C840'].map((c, i) => (
    <div key={c} style={{position: 'absolute', left: 14 + i * 20, top: 17.5, width: 12, height: 12, borderRadius: 6, background: c, boxShadow: 'inset 0 0 0 .5px rgba(0,0,0,.16)'}} />
  ))}</>
);

// The macOS arrow, hot spot at its tip.
const Arrow: React.FC<{x: number; y: number; down: boolean; click: number; size: number; opacity: number}> = ({x, y, down, click, size, opacity}) => {
  const press = down ? 0.86 : click < 0.3 ? lerp(0.86, 1, clamp((click - 0.11) / 0.16, 0, 1)) : 1;
  const ring = clamp(click / 0.42, 0, 1);
  return (
    <>
      {click < 0.42 && (
        <div style={{position: 'absolute', left: x, top: y, width: 0, height: 0, opacity}}>
          <div style={{position: 'absolute', left: -22, top: -22, width: 44, height: 44, borderRadius: 22, background: 'rgba(30,28,26,.16)', transform: `scale(${0.35 + 0.75 * (1 - Math.pow(1 - ring, 3))})`, opacity: 1 - ring}} />
        </div>
      )}
      <svg width={28 * size} height={28 * size} viewBox="0 0 28 28" style={{position: 'absolute', left: x - 5.2 * size * press, top: y - 3.4 * size * press, transform: `scale(${press})`, transformOrigin: '0 0', opacity, filter: 'drop-shadow(0 1.5px 2.5px rgba(0,0,0,.32))'}}>
        <path d="M5.5 3.2 L5.5 21.3 L10.2 16.9 L13.3 24.2 L16.6 22.8 L13.5 15.6 L20 15.6 Z" fill="#111" stroke="#fff" strokeWidth="1.5" strokeLinejoin="round" />
      </svg>
    </>
  );
};

// One line of type: words arrive one after another, rising out of a blur. *Asterisks* mark the
// phrase that carries the point; the rest is set quieter.
const Line: React.FC<{text: string; t: number; t0: number; out: number; size: number; weight?: number; ink?: boolean}> = ({text, t, t0, out, size, weight = 600, ink}) => {
  const words: {w: string; em: boolean}[] = [];
  text.split('*').forEach((part, i) => part.split(' ').filter(Boolean).forEach((w) => words.push({w, em: i % 2 === 1})));
  const anyEm = words.some((w) => w.em);
  return (
    <div style={{...display(size, weight), color: ink ? '#1C1B1A' : '#fff', whiteSpace: 'nowrap', textShadow: ink ? 'none' : '0 2px 24px rgba(0,0,0,.28)', opacity: 1 - out, transform: `translateY(${-10 * out}px)`, filter: out > 0.01 ? `blur(${6 * out}px)` : undefined}}>
      {words.map((x, i) => {
        const a = ramp(t, t0 + i * 0.055, t0 + i * 0.055 + 0.5);
        return <span key={i} style={{display: 'inline-block', marginRight: '0.26em', opacity: a * (anyEm && !x.em ? (ink ? 0.5 : 0.72) : 1), transform: `translateY(${(1 - a) * 18}px)`, filter: a < 0.99 ? `blur(${(1 - a) * 8}px)` : undefined}}>{x.w}</span>;
      })}
    </div>
  );
};

export const FilmComp: React.FC<{film: Film; tracks: Tracks; brand?: Brand}> = ({film, tracks, brand = {name: ''}}) => {
  const frame = useCurrentFrame();
  const {fps: FPS} = useVideoConfig();
  const music = film.music;
  const icon = brand.icon ?? 'icon.png';
  const t = frame / FPS;
  const pal = palettes[film.palette ?? (film.tone === 'ink' ? 'night' : 'meadow')] ?? palettes.meadow;
  const path = useMemo(() => cameraPath(film, tracks, FPS), [film, tracks, FPS]);
  const pose = path[Math.min(frame, path.length - 1)];
  const end = film.end.t0;
  const out = smooth(t, end, end + 0.9);         // the closing card: the frame sinks back and softens
  const intro = 1 - ramp(t, 0, 1.0);
  const fr = frameRect(film.win);
  const st = stage(pose, film.win);
  const pl = {s: fr.s0, left: 0, top: 0}; // the window is always whole inside its frame; the camera moves the stage
  const [ww, wh] = film.win;
  const sh = shotAt(film, t);
  const cur = sh.cursor === false ? null : pointer(tracks[sh.clip], clipTime(sh, t));
  const sinceCut = t - sh.start;
  const nextCut = film.shots.find((x) => x.start > t)?.start ?? 1e9;
  const curOpacity = clamp(sinceCut / 0.18, 0, 1) * clamp((nextCut - t) / 0.12, 0, 1) * (1 - out);
  const fscale = (1 - 0.045 * intro) * (1 - 0.08 * out);
  const lineY = fr.y + fr.h + (H - fr.y - fr.h) / 2; // centre of the strip under the frame

  return (
    <AbsoluteFill style={{background: '#1c1b22', fontFamily: sans}}>
      {/* the backdrop: never moves, only breathes with the camera (half its zoom), so it always fills the picture */}
      <div style={{position: 'absolute', inset: 0, transform: `scale(${1 + (st.S - 1) * 0.5})`, transformOrigin: '50% 50%'}}>
      {film.field ? <Field spec={film.field} t={t} dur={film.dur} keep={[{x: fr.x, y: fr.y, w: fr.w, h: fr.h}, {x: W / 2 - 480, y: H - 40 - 76, w: 960, h: 76}]} /> : <><Backdrop p={pal} t={t} /><Grain amount={pal.grain ?? 0.07} /></>}
      </div>
      <div style={{position: 'absolute', left: 0, top: 0, width: W, height: H, transform: `translate(${st.tx}px, ${st.ty}px) scale(${st.S})`, transformOrigin: '0 0'}}>
      {/* the frame */}
      <div style={{position: 'absolute', left: fr.x, top: fr.y + 30 * intro, width: fr.w, height: fr.h, transform: `scale(${fscale})`, transformOrigin: '50% 46%', opacity: (1 - out), filter: out > 0.001 ? `blur(${18 * out}px)` : undefined}}>
        <div style={{position: 'absolute', inset: 0, borderRadius: 16, boxShadow: '0 2px 6px rgba(10,14,30,.14), 0 30px 80px -10px rgba(16,22,48,.30), 0 60px 120px -40px rgba(16,22,48,.30), 0 0 0 1px rgba(0,0,0,.12)'}} />
        <div style={{position: 'absolute', inset: 0, borderRadius: 16, overflow: 'hidden', background: '#fff'}}>
          <div style={{position: 'absolute', left: pl.left, top: pl.top, width: ww, height: wh, transform: `scale(${pl.s})`, transformOrigin: '0 0'}}>
            {film.shots.map((x, i) => {
              const from = Math.round(x.start * FPS);
              const XF = Math.round(XF_S * FPS);
              const until = Math.round((film.shots[i + 1]?.start ?? film.dur) * FPS) + XF;
              if (frame < from - 1 || frame > until) return null;
              return (
                <Sequence key={i} from={from} durationInFrames={until - from} layout="none">
                  <OffthreadVideo muted src={staticFile(`clips/${x.clip}.mp4`)} startFrom={Math.round(x.from * FPS)} playbackRate={x.speed ?? 1}
                    style={{position: 'absolute', left: 0, top: 0, width: ww, height: wh, opacity: i === 0 ? 1 : clamp((frame - from + 1) / Math.round(XF_S * FPS), 0, 1)}} />
                </Sequence>
              );
            })}
            <Lights />
            {cur && cur.files && curOpacity > 0 && (sh.files ?? ['File']).slice(0, 3).reverse().map((name, i, all) => {
              const k = all.length - 1 - i; // 0 = the top card
              return (
                <div key={name} style={{position: 'absolute', left: cur.x + 10 + k * 7, top: cur.y + 12 + k * 7, width: 150, height: 40, borderRadius: 9, background: '#fff', boxShadow: '0 6px 18px rgba(0,0,0,.20), 0 0 0 .5px rgba(0,0,0,.14)', display: 'flex', alignItems: 'center', gap: 8, padding: '0 10px', opacity: curOpacity * (k ? 0.85 : 1), transform: `rotate(${k * 2.2 - 1}deg)`, fontSize: 12.5, fontWeight: 500, color: '#1b1a19', whiteSpace: 'nowrap', overflow: 'hidden'}}>
                  <div style={{width: 15, height: 19, borderRadius: 3, border: '1.4px solid #6f6a63', flex: 'none'}} />
                  <span style={{overflow: 'hidden', textOverflow: 'ellipsis'}}>{k ? '' : name}</span>
                </div>
              );
            })}
            {cur && cur.files && curOpacity > 0 && (sh.files?.length ?? 1) > 1 && (
              <div style={{position: 'absolute', left: cur.x + 150, top: cur.y + 2, minWidth: 22, height: 22, borderRadius: 11, background: '#E5484D', color: '#fff', fontSize: 12.5, fontWeight: 650, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '0 6px', opacity: curOpacity, boxShadow: '0 2px 6px rgba(0,0,0,.25)'}}>{sh.files!.length}</div>
            )}
            {cur && curOpacity > 0 && <Arrow x={cur.x} y={cur.y} down={cur.down} click={cur.click} size={1.25} opacity={curOpacity} />}
          </div>
          {/* a hairline of light on the frame's inner edge */}
          <div style={{position: 'absolute', inset: 0, borderRadius: 16, boxShadow: 'inset 0 0 0 1px rgba(255,255,255,.45)', pointerEvents: 'none'}} />
        </div>

        {/* measured numbers, pinned to a corner of the frame */}
        {(film.stats ?? []).map((c, i) => {
          if (t < c.t0 - 0.05 || t > c.t1 + 0.45) return null;
          const a = ramp(t, c.t0, c.t0 + 0.5) * (1 - smooth(t, c.t1, c.t1 + 0.35));
          return (
            <div key={i} style={{position: 'absolute', right: 28, top: 28, opacity: a, transform: `translateY(${(1 - ramp(t, c.t0, c.t0 + 0.7)) * -16}px)`}}>
              <div style={{background: 'rgba(14,14,18,.80)', backdropFilter: 'blur(24px)', color: '#fff', borderRadius: 26, padding: '22px 34px 24px', boxShadow: '0 30px 60px -16px rgba(0,0,0,.55), inset 0 0 0 1px rgba(255,255,255,.10)'}}>
                <div style={{...display(112, 650), fontFeatureSettings: "'tnum'", whiteSpace: 'nowrap'}}>{c.value}{c.unit && <span style={{...display(38, 500), marginLeft: 10, opacity: 0.7}}>{c.unit}</span>}</div>
                <div style={{...display(22, 500), letterSpacing: '0', opacity: 0.66, marginTop: 10, whiteSpace: 'nowrap'}}>{c.label}</div>
              </div>
            </div>
          );
        })}
      </div>

      </div>
      {film.field && (
        <div style={{position: 'absolute', left: 62, top: H - 40 - 76, height: 76, display: 'flex', alignItems: 'center', gap: 10, opacity: (film.open ? ramp(t, film.open.t1 + 0.3, film.open.t1 + 0.9) : ramp(t, 0.1, 0.6)) * (1 - out) * clamp(1 - (st.S - 1) / 0.06, 0, 1)}}>
          <div style={{...display(20, 600), color: '#fff', letterSpacing: '-0.025em', textShadow: '0 1px 2px rgba(0,0,0,.18), 0 0 24px rgba(0,0,0,.28)'}}>{brand.name}</div>
        </div>
      )}
      {/* the line under the frame: the name first, then the captions */}
      <div style={{position: 'absolute', left: 0, right: 0, top: film.field ? H - 40 - 76 : lineY - 40, height: film.field ? 76 : 80, display: 'flex', alignItems: 'center', justifyContent: 'center'}}>
        {film.open && t < film.open.t1 + 0.5 && (() => {
          const a = ramp(t, 0.2, 0.8), o = smooth(t, film.open.t1, film.open.t1 + 0.4);
          return (
            <div style={{position: 'absolute', display: 'flex', alignItems: 'center', gap: 18, opacity: a * (1 - o), transform: `translateY(${(1 - a) * 16 - 10 * o}px)`, filter: o > 0.01 ? `blur(${6 * o}px)` : undefined}}>
              <Img src={staticFile(icon)} style={{width: 58, height: 58, filter: 'drop-shadow(0 8px 14px rgba(0,0,0,.28))'}} />
              <div style={{...display(46, 650), color: '#fff', textShadow: '0 2px 24px rgba(0,0,0,.28)'}}>{brand.name}</div>
              {film.open.kicker && <div style={{...display(46, 500), color: 'rgba(255,255,255,.66)', textShadow: '0 2px 24px rgba(0,0,0,.28)', textTransform: 'capitalize'}}>{film.open.kicker}</div>}
            </div>
          );
        })()}
        {film.captions.map((c, i) => {
          if (t < c.t0 - 0.05 || t > c.t1 + 0.4) return null;
          const a = ramp(t, c.t0, c.t0 + 0.4) * (1 - smooth(t, c.t1, c.t1 + 0.3));
          return (
            <div key={i} style={{position: 'absolute', opacity: a, transform: `translateY(${(1 - ramp(t, c.t0, c.t0 + 0.55)) * 14}px) scale(${0.97 + 0.03 * ramp(t, c.t0, c.t0 + 0.55)})`}}>
              <div style={{height: 76, display: 'flex', alignItems: 'center', padding: '0 38px', borderRadius: 38, background: 'rgba(18,20,24,.42)', backdropFilter: 'blur(32px) saturate(1.3)', boxShadow: 'inset 0 0 0 1px rgba(255,255,255,.18), 0 16px 40px -12px rgba(0,0,0,.4)', ...display(40, 560), color: '#fff', whiteSpace: 'nowrap', letterSpacing: '-0.01em'}}>
                {c.text.replace(/\*/g, '')}
              </div>
            </div>
          );
        })}
      </div>

      {/* closing card */}
      {t >= end && (() => {
        const a = ramp(t, end + 0.25, end + 0.95);
        return (
          <AbsoluteFill style={{alignItems: 'center', justifyContent: 'center', flexDirection: 'column'}}>
            <AbsoluteFill style={{background: 'rgba(0,0,0,.18)', opacity: out}} />
            <Img src={staticFile(icon)} style={{position: 'relative', width: 156, height: 156, opacity: a, transform: `translateY(${(1 - a) * 22}px) scale(${0.92 + 0.08 * a})`, filter: 'drop-shadow(0 26px 34px rgba(0,0,0,.32))'}} />
            <div style={{position: 'relative', ...display(150, 620), color: '#fff', marginTop: 22, opacity: a, transform: `translateY(${(1 - a) * 22}px)`, textShadow: '0 4px 40px rgba(0,0,0,.25)'}}>{brand.name}</div>
            <div style={{position: 'relative', marginTop: 26}}><Line text={film.end.line} t={t} t0={end + 0.6} out={0} size={46} weight={550} /></div>
            <div style={{position: 'relative', ...display(24, 500), letterSpacing: '0', color: 'rgba(255,255,255,.72)', whiteSpace: 'pre', marginTop: 58, opacity: ramp(t, end + 1.1, end + 1.8)}}>{film.end.sub ?? brand.endSub ?? ''}</div>
          </AbsoluteFill>
        );
      })()}
      {music && <Audio src={staticFile(music)} startFrom={Math.round((film.musicFrom ?? 0) * FPS)} volume={(f) => { if (film.musicFade === false) return 1; const tt = f / FPS; return Math.min(1, tt / 0.3) * Math.min(1, Math.max(0, (film.dur - tt) / 2)); }} />}
    </AbsoluteFill>
  );
};
