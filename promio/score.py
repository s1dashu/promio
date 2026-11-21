"""score — an original bed of felt piano over a soft pad, with the film's own sounds laid in from its
spec and pointer tracks (a tick for each click, softer ticks for typing, a breath of air under each camera
move, a low bloom under the closing card). All synthesised: nothing to license, no Content ID claims.
The bar grid is fitted to the film: the closing card lands on a downbeat."""
import os
import numpy as np
from scipy import signal
from scipy.io import wavfile

SR = 48000
def make(film, tracks, out_path, seed=7, key='D', bpm=84., mood='warm', sfx=None):
    sfx = (0.45 if mood == 'quiet' else 1.0) if sfx is None else sfx
    rng = np.random.default_rng(seed)
    DUR = film['dur']; N = int(DUR * SR); END = film['end']['t0']

    def midi(n): return 440. * 2 ** ((n - 69) / 12)
    ROOT = {'C': 60, 'D': 62, 'E': 64, 'F': 65, 'G': 67, 'A': 57, 'B': 59, 'Eb': 63, 'Bb': 58}[key]
    # Four chords, each as (bass, pad notes, arpeggio notes) in semitones from the root. No thirds in the
    # bass, ninths and sixths on top: open, unhurried, nothing that asks for attention.
    MOODS = {
        'warm':   [(0, [0, 7, 14, 16], [12, 16, 19, 26, 23, 19]), (-3, [-3, 4, 12, 14], [9, 12, 16, 24, 19, 16]),
                   (-7, [-7, 0, 9, 14], [5, 9, 12, 21, 16, 12]), (-5, [-5, 2, 11, 14], [7, 11, 14, 23, 19, 14])],
        'night':  [(-3, [-3, 4, 12, 14], [9, 12, 16, 24, 19, 16]), (-7, [-7, 0, 9, 14], [5, 9, 12, 21, 16, 12]),
                   (0, [0, 7, 14, 16], [12, 16, 19, 26, 23, 19]), (-5, [-5, 2, 9, 14], [7, 9, 14, 21, 19, 14])],
        'bright': [(0, [0, 7, 14, 16], [12, 19, 16, 26, 23, 19]), (-5, [-5, 2, 11, 14], [7, 14, 11, 23, 19, 14]),
                   (-3, [-3, 4, 12, 16], [9, 16, 12, 24, 19, 16]), (-7, [-7, 0, 9, 14], [5, 12, 9, 21, 16, 12])],
    }
    quiet = mood == 'quiet'          # a few soft notes over a held pad; sounds barely there
    CH = MOODS['warm' if quiet else mood]
    if quiet: bpm = min(bpm, 64)
    # Fit the tempo so a bar line falls exactly on the closing card.
    beat0 = 60 / bpm; bars = max(4, round(END / (4 * beat0))); BEAT = END / (4 * bars); BAR = 4 * BEAT

    def env_adsr(n, att, rel):
        e = np.ones(n); na, nr = min(n, int(att * SR)), min(n, int(rel * SR))
        if na: e[:na] = np.sin(np.linspace(0, np.pi / 2, na)) ** 2
        if nr: e[-nr:] *= np.cos(np.linspace(0, np.pi / 2, nr)) ** 2
        return e

    def put(buf, t, x, pan=0., gain=1.):
        i = int(t * SR)
        if i >= N or i < 0: return
        x = x[:N - i]; l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
        buf[i:i + len(x), 0] += x * l * gain; buf[i:i + len(x), 1] += x * r * gain

    def piano(f, dur, vel):
        """A felt piano: a few partials, slightly stretched, the high ones dying first; a soft hammer."""
        n = int(dur * SR); t = np.arange(n) / SR; y = np.zeros(n)
        for k in range(1, 9):
            fk = f * k * np.sqrt(1 + 0.00035 * k * k)
            if fk > 7000: break
            amp = (1 / k ** 1.9) * (0.5 + 0.5 * vel) ** (k - 1)
            y += amp * np.exp(-t * (1.1 + 0.55 * k) * (f / 220) ** 0.35) * np.sin(2 * np.pi * fk * t + rng.uniform(0, 0.4))
        thump = rng.standard_normal(n) * np.exp(-t * 180) * 0.05
        y = (y + thump) * (1 - np.exp(-t * 320))
        return y * vel * env_adsr(n, 0.002, 0.08)

    def pad(f, dur):
        n = int(dur * SR); t = np.arange(n) / SR; y = np.zeros(n)
        for det in (-0.07, 0.0, 0.06):
            ff = f * 2 ** (det / 12)
            y += np.sin(2 * np.pi * ff * t + rng.uniform(0, 6.28)) + 0.22 * np.sin(2 * np.pi * 2 * ff * t + rng.uniform(0, 6.28)) + 0.06 * np.sin(2 * np.pi * 3 * ff * t)
        y *= 1 + 0.12 * np.sin(2 * np.pi * 0.17 * t + rng.uniform(0, 6.28))
        return y / 3 * env_adsr(n, min(1.4, dur * 0.4), min(1.8, dur * 0.45))

    def noise_band(dur, lo, hi):
        n = int(dur * SR); x = rng.standard_normal(n)
        b, c = signal.butter(2, [lo / (SR / 2), hi / (SR / 2)], 'band'); return signal.lfilter(b, c, x)

    music = np.zeros((N, 2)); wet = np.zeros((N, 2)); fx = np.zeros((N, 2))
    nb = int(np.ceil(DUR / BAR)) + 1
    for bar in range(nb):
        t0 = bar * BAR
        if t0 >= DUR: break
        last = t0 >= END - 1e-6
        bass, pads, arp = CH[0] if last else CH[bar % 4]
        hold = (DUR - t0) if last else BAR * 1.12
        for j, s in enumerate(pads):
            put(music, t0 - 0.25 if t0 > 0.3 else t0, pad(midi(ROOT - 12 + s), hold + 0.5) * 0.085, pan=(-0.5, 0.5, -0.25, 0.25)[j % 4])
        put(music, t0, pad(midi(ROOT - 24 + bass), hold) * 0.085 * (0.6 if bar == 0 else 1))
        if last:
            for j, s in enumerate([0, 7, 12, 16, 19]):
                v = piano(midi(ROOT + s), 5.0, 0.5 - 0.05 * j); put(music, t0 + j * 0.045, v * 0.5, pan=-0.3 + 0.15 * j); put(wet, t0 + j * 0.045, v * 0.5)
            break
        # Eighth-note arpeggio, thinned at the start and before the end so the film opens and closes on air.
        density = 0.45 if bar == 0 else 0.7 if bar == 1 else 0.6 if t0 + BAR >= END - 1e-6 else 1.0
        for e in range(8):
            if quiet:
                # one note on the downbeat, sometimes a second on beat three — space between them
                if e not in (0, 4) or (e == 4 and rng.random() > 0.55): continue
            elif e not in (0, 3, 6) and rng.random() > density * (0.9 if e % 2 == 0 else 0.62): continue
            s = arp[(e + (bar // 4) * 2) % len(arp)]
            vel = (0.62 if e in (0, 4) else 0.42) * rng.uniform(0.82, 1.08)
            tt = t0 + e * BEAT / 2 + rng.uniform(-0.006, 0.010)
            if quiet: vel *= 0.75
            v = piano(midi(ROOT + s - (12 if quiet and s > 19 else 0)), 3.4 if quiet else 2.6, vel); put(music, tt, v * 0.42, pan=rng.uniform(-0.35, 0.35)); put(wet, tt, v * (0.6 if quiet else 0.42))
        if bar >= 2 and not quiet:  # a brushed off-beat, barely there
            for e in (2, 6):
                x = noise_band(0.09, 3500, 9000) * np.exp(-np.arange(int(0.09 * SR)) / SR * 60) * 0.035
                put(music, t0 + e * BEAT / 2, x, pan=0.2)

    # Reverb: a decaying noise tail, a different one per ear.
    def reverb(x, secs=2.4, mix=0.5):
        n = int(secs * SR); t = np.arange(n) / SR; out = np.zeros_like(x)
        for c in range(2):
            ir = rng.standard_normal(n) * np.exp(-t * 2.6); ir[:int(0.012 * SR)] = 0
            b, cc = signal.butter(2, [220 / (SR / 2), 4200 / (SR / 2)], 'band'); ir = signal.lfilter(b, cc, ir)
            out[:, c] = signal.fftconvolve(x[:, c], ir)[:len(x)] * 0.02
        return out * mix
    music += reverb(wet, mix=1.0) + reverb(music, secs=1.6, mix=0.25)

    # The film's own sounds.
    def clip_to_film(shot, nxt, tc):
        t = shot['start'] + (tc - shot['from']) / shot.get('speed', 1)
        return t if shot['start'] - 1e-6 <= t < nxt else None
    def add(*xs):
        y = np.zeros(max(len(x) for x in xs))
        for x in xs: y[:len(x)] += x
        return y
    def tick(freq, dur, noise=0.5, dec=220):
        n = int(dur * SR); t = np.arange(n) / SR
        return (np.sin(2 * np.pi * freq * t) * (1 - noise) + noise_band(dur, freq * 0.8, freq * 2.2) * noise) * np.exp(-t * dec)
    shots = film['shots']
    for i, sh in enumerate(shots):
        nxt = shots[i + 1]['start'] if i + 1 < len(shots) else END
        last_key = -1
        for tc, x, y, what in tracks.get(sh['clip'], []):
            t = clip_to_film(sh, nxt, tc)
            if t is None or t >= END: continue
            pan = (x / film['win'][0] - 0.5) * 0.8
            if what in ('click', 'down'):
                put(fx, t, add(tick(1500, 0.05, 0.35) * 0.22, tick(260, 0.06, 0.1, 90) * 0.20) * sfx, pan)
            elif what in ('up', 'filedrop'):
                put(fx, t, add(tick(900, 0.06, 0.4, 150) * 0.16, tick(170, 0.09, 0.1, 60) * 0.22) * sfx, pan)
            elif what == 'key' and t - last_key > 0.03:
                last_key = t
                put(fx, t, add(tick(rng.uniform(1900, 2700), 0.035, 0.75, 260) * rng.uniform(0.07, 0.11), tick(rng.uniform(190, 240), 0.04, 0.2, 140) * 0.06) * sfx, pan * 0.5)
    # A breath of air under each real camera move (a change of zoom).
    z = 1.0
    for k in sorted(film['cam'], key=lambda k: k['t']):
        nz = k.get('z', z)
        if abs(np.log(nz / z)) > 0.12 and 0.2 < k['t'] < END:
            d = 0.85; n = int(d * SR); t = np.arange(n) / SR
            w = noise_band(d, 500, 2600) * np.sin(np.pi * t / d) ** 2 * 0.045 * sfx * min(1.5, abs(np.log(nz / z)) / 0.4)
            put(fx, k['t'], w, pan=0.3 if nz > z else -0.3)
        z = nz
    # Cuts: a soft page turn.
    for sh in shots[1:]:
        d = 0.22; n = int(d * SR); t = np.arange(n) / SR
        put(fx, sh['start'] - 0.05, noise_band(d, 1800, 6000) * np.sin(np.pi * t / d) ** 3 * 0.03)
    # The closing card: a low bloom.
    n = int(2.5 * SR); t = np.arange(n) / SR
    put(fx, END, (np.sin(2 * np.pi * midi(ROOT - 24) * t) + 0.4 * np.sin(2 * np.pi * midi(ROOT - 12) * t)) * np.exp(-t * 1.3) * (1 - np.exp(-t * 14)) * 0.13)
    fx += reverb(fx, secs=0.9, mix=0.35)

    mix = music + fx
    b, c = signal.butter(2, 38 / (SR / 2), 'high'); mix = signal.lfilter(b, c, mix, axis=0)
    fade = np.ones(N); nf = int(1.6 * SR); fade[-nf:] = np.cos(np.linspace(0, np.pi / 2, nf)) ** 2; ni = int(0.25 * SR); fade[:ni] = np.linspace(0, 1, ni)
    mix *= fade[:, None]
    # Level: about -17 LUFS (approximated by RMS over the loud half), peaks under -1 dBFS, soft-clipped.
    frames = mix.reshape(-1, 2)[:N - N % 4800].reshape(-1, 4800, 2); rms = np.sqrt((frames ** 2).mean(axis=(1, 2)))
    loud = np.sqrt((np.sort(rms)[len(rms) // 2:] ** 2).mean())
    mix *= 10 ** ((-23 if quiet else -19) / 20) / max(loud, 1e-9)
    mix = np.tanh(mix * 1.15) / 1.15
    peak = np.abs(mix).max()
    if peak > 0.89: mix *= 0.89 / peak
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    wavfile.write(out_path, SR, (mix * 32767).astype(np.int16))
    return f'{out_path}  {DUR:.1f}s  {bars} bars at {60 / BEAT:.1f} bpm  peak {20 * np.log10(np.abs(mix).max()):.1f} dBFS'

