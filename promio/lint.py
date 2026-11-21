"""Checks on a film spec that catch, before rendering, the mistakes that cost a render to find."""
import pathlib
from . import media, framing

MAX_Z = 2.2


def check(proj, film):
    E, W = [], []  # errors, warnings
    dur = film.get('dur', 0); end = film.get('end', {}).get('t0', dur)
    for k in ('id', 'dur', 'win', 'shots', 'cam', 'captions', 'end'):
        if k not in film: E.append(f'missing "{k}"')
    if end >= dur: E.append(f'end.t0 {end} is not before dur {dur}')
    shots = film.get('shots', [])
    if [s['start'] for s in shots] != sorted(s['start'] for s in shots): E.append('shots are not in start order')
    if shots and shots[0]['start'] != 0: E.append('the first shot must start at 0')
    lens = {}
    for i, s in enumerate(shots):
        p = proj.public / 'clips' / f"{s['clip']}.mp4"
        if not p.exists(): E.append(f"shot {i}: clip {s['clip']} not found ({p})"); continue
        if s['clip'] not in lens: lens[s['clip']] = media.probe(p)['dur']
        nxt = shots[i + 1]['start'] if i + 1 < len(shots) else dur
        need = s['from'] + (nxt - s['start']) * s.get('speed', 1)
        if need > lens[s['clip']] + 0.05:
            frz = s['start'] + (lens[s['clip']] - s['from']) / s.get('speed', 1)
            if frz < end + 0.3:  # once the closing card is up the window is fading out anyway
                (E if frz < end else W).append(f"shot {i} ({s['clip']}): runs to {need:.2f}s of the clip but it is {lens[s['clip']]:.2f}s long — the picture freezes from film {frz:.2f}s")
        if s.get('speed', 1) > 2: W.append(f"shot {i}: speed {s['speed']} (above 2 reads as fast-forward)")
    cam = film.get('cam', [])
    if [c['t'] for c in cam] != sorted(c['t'] for c in cam): E.append('cam keys are not in time order')
    for c in cam:
        if c.get('z', 1) > MAX_Z: W.append(f"cam t={c['t']}: zoom {c['z']} > {MAX_Z} (the recording softens)")
    caps = film.get('captions', [])
    for i, c in enumerate(caps):
        txt = c['text'].replace('*', '')
        if c['t1'] <= c['t0']: E.append(f'caption {i}: t1 before t0')
        if c['t1'] > end: W.append(f'caption {i} "{txt}" runs into the closing card ({c["t1"]} > {end})')
        if c.get('spoken'): continue  # narrated: it is up while it is said, and heard as well as read
        if len(txt.split()) > 7: W.append(f'caption {i} "{txt}": {len(txt.split())} words (7 at most reads in time)')
        if c['t1'] - c['t0'] < 0.25 * len(txt.split()) + 0.8: W.append(f'caption {i} "{txt}": {c["t1"] - c["t0"]:.1f}s may be too short to read')
        if i and c['t0'] < caps[i - 1]['t1'] + 0.3: W.append(f'caption {i} starts {c["t0"] - caps[i - 1]["t1"]:+.2f}s after the previous ends (they would overlap)')
        est = len(txt) * 40 * 0.53 + 76
        if est > 1500: W.append(f'caption {i} "{txt}": about {est:.0f}px wide, close to the frame width')
    if film.get('music') and not (proj.public / film['music']).exists(): W.append(f"music {film['music']} not found (run `promio score {film.get('id')}`)")
    fld = film.get('field')
    if fld:
        for sub in ('blur', 'mid'):
            if not (proj.public / 'photo' / sub / f"{fld['photo']}.jpg").exists(): E.append(f"field photo {fld['photo']}: photo/{sub}/ missing (run `promio photo bake {fld['photo']}`)")
    tr = proj.tracks_of(film.get('id', ''))
    for s in shots:
        if s.get('cursor', True) and s['clip'] not in tr: W.append(f"clip {s['clip']} has no pointer track (no pointer will be drawn)")
    if shots and not E:
        try:
            for t0, t1, msg in framing.check(film, tr):
                W.append(f'{t0:.2f}s' + (f'–{t1:.2f}s' if t1 > t0 + 0.01 else '') + f': {msg}')
        except Exception as e: W.append(f'(framing check skipped: {e})')
    return E, sorted(set(W), key=W.index)
