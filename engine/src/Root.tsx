// One composition, "film". Everything about it comes in as input props from the promio CLI:
// {film, tracks, brand}. Its length and frame rate follow the film.
import React from 'react';
import {Composition} from 'remotion';
import {FilmComp} from './kit/Film';
import {Film, Tracks, Brand} from './kit/spec';
import {W, H} from './kit/theme';

type Props = {film: Film; tracks: Tracks; brand: Brand};
const empty: Props = {film: {id: 'empty', dur: 1, win: [1440, 900], shots: [], cam: [], captions: [], end: {t0: 99, line: ''}} as Film, tracks: {}, brand: {name: 'Promio'}};

export const Root: React.FC = () => (
  <Composition id="film" component={FilmComp as any} width={W} height={H} fps={60} durationInFrames={60} defaultProps={empty}
    calculateMetadata={({props}) => { const p = props as Props; const fps = p.film.fps ?? 60; return {fps, durationInFrames: Math.max(1, Math.round(p.film.dur * fps))}; }} />
);
