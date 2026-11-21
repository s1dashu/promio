"""Where things are on screen, frame by frame, without rendering: the same camera spring, stage transform
and pointer interpolation as the renderer (engine/src/kit/camera.ts, spec.ts), so a film's framing can be
checked and its camera planned from the spec and the pointer tracks alone."""
import bisect, math

W, H = 1920, 1080
SUB = 4
CAPTION = (40, 76)  # bottom margin, height of the caption pill (engine/src/kit/Film.tsx)


def frame_rect(win):
    s0 = min(1460 / win[0], 860 / win[1])
    w, h = win[0] * s0, win[1] * s0
    return (W - w) / 2, 36, w, h, s0


def shot_at(film, t):
    s = film['shots'][0]
    for x in film['shots']:
        if x['start'] <= t: s = x
    return s


def clip_time(s, t): return s['from'] + (t - s['start']) * s.get('speed', 1)


def pointer(track, tc):
    if not track: return None
    i = max(0, bisect.bisect_right([e[0] for e in track], tc) - 1)
    a, b = track[i], track[min(i + 1, len(track) - 1)]
    k = min(1, max(0, (tc - a[0]) / (b[0] - a[0]))) if b[0] > a[0] else 0
    return a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k


def camera_path(film, tracks, fps=None):
    fps = fps or film.get('fps', 60)
    ww, wh = film['win']
    keys = sorted(film.get('cam', []), key=lambda k: k['t'])
    first = keys[0] if keys else {'t': 0}
    p = [first.get('x', ww / 2), first.get('y', wh / 2), math.log(first.get('z', 1))]
    v = [0., 0., 0.]
    cur = {'x': p[0], 'y': p[1], 'z': first.get('z', 1)}
    out, ki = [], 0
    for f in range(math.ceil(film['dur'] * fps) + 1):
        for s in range(SUB):
            t = (f + s / SUB) / fps
            while ki < len(keys) and keys[ki]['t'] <= t:
                k = keys[ki]; ki += 1
                cur = {**{x: y for x, y in cur.items() if x not in ('follow', 'w')}, **k, 'x': k.get('x', cur['x']), 'y': k.get('y', cur['y']), 'z': k.get('z', cur['z'])}
            tx, ty = cur['x'], cur['y']
            if cur.get('follow'):
                sh = shot_at(film, t); c = pointer(tracks.get(sh['clip']), clip_time(sh, t))
                amt = 1 if cur['follow'] is True else cur['follow']
                if c: tx += (c[0] - tx) * amt; ty += (c[1] - ty) * amt
            w = cur.get('w', 5.2); dt = 1 / fps / SUB
            for j, target in enumerate((tx, ty, math.log(cur['z']))):
                a = -2 * w * v[j] - w * w * (p[j] - target); v[j] += a * dt; p[j] += v[j] * dt
        out.append((p[0], p[1], math.exp(p[2])))
    return out


def stage(pose, win):
    fx0, fy0, fw, fh, s0 = frame_rect(win)
    S = 1 + (max(1, pose[2]) - 1) * 0.6
    cx, cy = W / 2, fy0 + fh / 2
    fx, fy = fx0 + pose[0] * s0, fy0 + pose[1] * s0
    m = 28
    def keep(f, lo, hi, before, after):
        return lo + (hi - lo) * before / (before + after) if hi - lo <= before + after else min(max(f, lo + before), hi - after)
    fx = keep(fx, fx0 - m, fx0 + fw + m, cx / S, (W - cx) / S)
    fy = keep(fy, fy0 - m, fy0 + fh + m, cy / S, (H - cy) / S)
    if S <= 1.001: fx, fy = cx, cy
    return S, cx - fx * S, cy - fy * S


def to_screen(pt, pose, win):
    fx0, fy0, fw, fh, s0 = frame_rect(win)
    S, tx, ty = stage(pose, win)
    return (fx0 + pt[0] * s0) * S + tx, (fy0 + pt[1] * s0) * S + ty


def caption_rect(text):
    w = len(text.replace('*', '')) * 40 * 0.53 + 76
    return W / 2 - w / 2, H - CAPTION[0] - CAPTION[1], w, CAPTION[1]


def events_in_film(film, tracks, kinds=('down', 'up', 'click', 'filedrop')):
    """Pointer events that land in the cut: (film t, kind, x, y, shot index)."""
    out, shots = [], film['shots']
    end = film['end']['t0']
    for i, s in enumerate(shots):
        nxt = shots[i + 1]['start'] if i + 1 < len(shots) else end
        for t, x, y, w in tracks.get(s['clip'], []):
            if w in kinds:
                ft = s['start'] + (t - s['from']) / s.get('speed', 1)
                if s['start'] <= ft < nxt: out.append((ft, w, x, y, i))
    return sorted(out)


def check(film, tracks, fps=30):
    """Problems a viewer would see, found from the spec alone: [(t0, t1, message)]."""
    path = camera_path(film, tracks, 60); win = film['win']; end = film['end']['t0']
    issues = []
    def pose_at(t): return path[min(len(path) - 1, round(t * 60))]
    # 1. the pointer leaves the picture while it is drawn
    run = None
    for f in range(int(end * fps)):
        t = f / fps; sh = shot_at(film, t)
        c = pointer(tracks.get(sh['clip']), clip_time(sh, t)) if sh.get('cursor', True) else None
        off = False
        if c:
            x, y = to_screen(c, pose_at(t), win); off = not (12 <= x <= W - 12 and 12 <= y <= H - 12)
        if off and run is None: run = t
        if not off and run is not None:
            if t - run >= 0.15: issues.append((run, t, 'the pointer is outside the picture'))
            run = None
    # 2. presses: on screen, clear of the edges, not under a caption
    for t, w, x, y, i in events_in_film(film, tracks):
        if film['shots'][i].get('cursor', True) is False: continue
        sx, sy = to_screen((x, y), pose_at(t), win)
        if not (60 <= sx <= W - 60 and 40 <= sy <= H - 40):
            issues.append((t, t, f'{w} at ({x:.0f},{y:.0f}) lands at screen ({sx:.0f},{sy:.0f}), at the edge of the picture'))
        for c in film.get('captions', []):
            if c['t0'] <= t <= c['t1'] + 0.3:
                cx, cy, cw, ch = caption_rect(c['text'])
                if cx - 30 <= sx <= cx + cw + 30 and cy - 40 <= sy <= cy + ch + 20:
                    issues.append((t, t, f'{w} at ({x:.0f},{y:.0f}) happens under the caption "{c["text"].replace("*", "")}"'))
    # 3. captions over the window: fine at a glance, but one may cover what it names — one line, the times to look at
    over = []
    for c in film.get('captions', []):
        tm = (c['t0'] + c['t1']) / 2
        cx, cy, cw, ch = caption_rect(c['text'])
        if to_screen((win[0] / 2, win[1]), pose_at(tm), win)[1] > cy + 6: over.append(tm)
    if over: issues.append((over[0], over[-1], 'captions sit over the pushed-in window at ' + ', '.join(f'{x:.1f}s' for x in over) + ': `promio still` there to be sure none hides what it names'))
    # 4. the action passes under a caption for a while
    for c in film.get('captions', []):
        cx, cy, cw, ch = caption_rect(c['text']); hidden = 0.
        for f in range(int(c['t0'] * fps), int(c['t1'] * fps)):
            t = f / fps; sh = shot_at(film, t)
            p = pointer(tracks.get(sh['clip']), clip_time(sh, t)) if sh.get('cursor', True) else None
            if p:
                sx, sy = to_screen(p, pose_at(t), win)
                if cx - 20 <= sx <= cx + cw + 20 and cy - 30 <= sy <= cy + ch + 10: hidden += 1 / fps
        if hidden > 0.4: issues.append((c['t0'], c['t1'], f'the pointer spends {hidden:.1f}s under the caption "{c["text"].replace("*", "")}"'))
    return issues


def autocam(film, tracks, push=1.6, click_push=1.3):
    """A first camera from the pointer: establish each shot wide, push in and follow through each drag,
    lean in on clicks, breathe out when nothing happens for a while, wide for the closing card."""
    win = film['win']; end = film['end']['t0']
    keys = [{'t': 0, 'z': 1}]
    ev = events_in_film(film, tracks)
    for i, s in enumerate(film['shots']):
        if i and s.get('cursor', True): keys.append({'t': round(s['start'], 2), 'z': 1.0})
    downs = [e for e in ev if e[1] in ('down',)]
    for t, w, x, y, i in ev:
        if w == 'down':
            up = next((e for e in ev if e[1] == 'up' and e[0] > t), None)
            keys.append({'t': round(max(0.6, t - 0.6), 2), 'z': push, 'x': round(x), 'y': round(y), 'follow': 0.3, 'w': 3.6})  # follow lightly: the drag should travel across the picture, not pin the item to its centre
            if up:
                nxt = next((e for e in ev if e[0] > up[0] + 0.1), None)
                if not nxt or nxt[0] - up[0] > 2.4: keys.append({'t': round(up[0] + 0.9, 2), 'z': 1.0})
        elif w in ('click', 'filedrop'):
            if any(abs(d[0] - t) < 0.2 for d in downs): continue
            keys.append({'t': round(max(0.6, t - 0.7), 2), 'z': click_push, 'x': round(x), 'y': round(y), 'follow': 0.5})
            nxt = next((e for e in ev if e[0] > t + 0.1), None)
            if not nxt or nxt[0] - t > 2.6: keys.append({'t': round(t + 1.1, 2), 'z': 1.0})
    keys.append({'t': end, 'z': 1})
    keys = sorted(keys, key=lambda k: k['t'])
    out = []
    for k in keys:  # a later key within 0.35 s replaces an earlier one
        if out and k['t'] - out[-1]['t'] < 0.35: out[-1] = k
        else: out.append(k)
    return [k for k in out if k['t'] <= end]


def idle(track, clip_motion=None, fps=60, min_s=0.8):
    """Stretches of a clip where the pointer does not move and (if the clip's per-frame motion is given) the
    picture does not change either: waiting that can be cut. [(t0, t1)] in clip time."""
    if not track: return []
    times = [e[0] for e in track]
    spans, last = [], times[0]
    moving = [e[0] for e in track if e[3] in ('move', 'drag', 'down', 'up', 'click', 'key', 'filedrag', 'filedrop')]
    pts = sorted(set(round(t, 3) for t in moving))
    for a, b in zip(pts, pts[1:]):
        if b - a >= min_s:
            if clip_motion is not None:
                fa, fb = int(a * fps) + 2, int(b * fps) - 1
                seg = clip_motion[fa:fb]
                if len(seg) and seg.sum() > 0.15 * len(seg): continue  # the picture is still moving (an animation, a scroll settling)
            spans.append((round(a + 0.15, 2), round(b - 0.15, 2)))
    return spans
