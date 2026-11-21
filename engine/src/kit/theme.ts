// The look of every film: a field of colour, the window in a frame, one typeface.
import '@fontsource-variable/inter/opsz.css';
import '@fontsource-variable/geist-mono';

export const FPS = 60; // default; a film may set its own (spec.fps), read through useVideoConfig
export const W = 1920;
export const H = 1080;

// A backdrop is a vertical wash (top → bottom) with three drifting lights. The bottom is always
// deep enough for white type. One palette per film, so a week of posts reads as a set, not a repeat.
export type Palette = {wash: [string, string, string]; lights: [string, string, string]; dark?: boolean; ink?: boolean; image?: string; grain?: number; shade?: number};
export const palettes: Record<string, Palette> = {
  meadow: {wash: ['#8EC5F2', '#6FB6A8', '#1E5B48'], lights: ['#CDE9FF', '#D9F0B8', '#2F8F6B']},
  dusk:   {wash: ['#F6C29A', '#E2788A', '#4A2C6E'], lights: ['#FFE3C2', '#FF9E8A', '#7A49B5']},
  clay:   {wash: ['#F3DDB8', '#E0915E', '#6E2F26'], lights: ['#FFF1D6', '#F7B27A', '#A8452F']},
  night:  {wash: ['#1A2A6C', '#2A1F6B', '#0A0D24'], lights: ['#3F6BFF', '#8A4BFF', '#12C2E9'], dark: true},
  sea:    {wash: ['#A5DEEE', '#3C9CCB', '#0F426B'], lights: ['#E3F8FF', '#6FD0E8', '#1F6FB5']},
  // candidates, 2026-11-18: matte, low chroma, one hue family, coarse still grain
  stone:  {wash: ['#DDD9D2', '#CBC6BD', '#B4AEA4'], lights: ['#F4F1EB', '#E6E2D8', '#C9CBBE'], ink: true, grain: 0.16, shade: 0},
  sage:   {wash: ['#C9D2C4', '#A9B8A6', '#6F8272'], lights: ['#E7ECDF', '#C4D3C8', '#8FA595'], grain: 0.16, shade: 0.12},
  frost:  {wash: ['#9DB7C9', '#8FAE9A', '#4E6B55'], lights: ['#000', '#000', '#000'], image: 'meadow.png', grain: 0.16, shade: 0.14},
  char:   {wash: ['#2B2A28', '#201F1E', '#151514'], lights: ['#5A5650', '#3A3936', '#2E3A34'], dark: true, grain: 0.2, shade: 0},
  dawn:   {wash: ['#E6D9CE', '#D7BFB4', '#9C8A93'], lights: ['#F7EDE0', '#EBCDBE', '#B9A9C0'], grain: 0.16, shade: 0.1},
  iris:   {wash: ['#D3C2F7', '#8C78E6', '#2F2678'], lights: ['#F6E1FF', '#F29BC8', '#5B49D6']},
};

export const sans = "'Inter Variable', -apple-system, 'Helvetica Neue', sans-serif";
export const mono = "'Geist Mono Variable', ui-monospace, monospace";
// Display setting of Inter: optical size up, tight tracking.
export const display = (size: number, weight = 600): React.CSSProperties => ({fontFamily: sans, fontSize: size, fontWeight: weight, letterSpacing: `${size >= 90 ? -0.045 : size >= 40 ? -0.032 : -0.02}em`, fontVariationSettings: `'opsz' ${Math.min(32, Math.max(14, size))}`, lineHeight: 1.05});

export const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
// 0→1 over [a,b] seconds, eased (quick to arrive, long to settle)
export const ramp = (t: number, a: number, b: number) => { const k = clamp((t - a) / (b - a), 0, 1); return 1 - Math.pow(1 - k, 4); };
export const smooth = (t: number, a: number, b: number) => { const k = clamp((t - a) / (b - a), 0, 1); return k * k * k * (10 - 15 * k + 6 * k * k); };
