"""director.py — write harness scripts the way a person uses the app.
Coordinates are window points (a 1440×900 window; a probe still scaled to 1440 wide reads 1 px = 1 pt).
Every helper returns a list of script lines; a take is their concatenation.

    from promio.director import *
    s = start() + home() + rec('drag') + click(174, 476) + drag([(174, 476), (110, 300), (90, 228)], hold=1.2) + stop()

For a website (capture adapter "web") begin with page(url) instead of start(): it opens the page in headless
Chrome, waits for it in real time, then starts the virtual clock. Everything after works the same; `pagescroll(y)`
scrolls the page itself.

In lockstep (promio take) `wait`, `glide`, `dragpath`, `scroll`, `typing` are exact in video time.
"""
import math

W, H = 1440, 900
_at = [700., 880.]

def _dist(x, y): return math.hypot(x - _at[0], y - _at[1])
def start(w=W, h=H, settle=2500):
    """Window size and a pause for the library to load. The pointer parks bottom centre."""
    _at[:] = [w * 0.5, h - 20]
    return [f"resize {w} {h}", f"wait {settle}", f"move {_at[0]:.0f} {_at[1]:.0f}"]
def page(url, w=1440, h=852, scale=2, settle=2500, at=None):
    """Web takes: a w×h viewport (CSS px, rendered at `scale`), open `url`, let it load for `settle` ms of real time,
    park the pointer, then start the virtual clock (from here on every duration is exact video time)."""
    global W, H; W, H = w, h
    _at[:] = list(at or (w * 0.5, h - 30))
    return [f"viewport {w} {h} {scale}", f"goto {url}", f"sleep {int(settle)}", f"move {_at[0]:.0f} {_at[1]:.0f}", "clock"]
def pagescroll(y, ms=1200): return [f"pagescroll {int(y)} {int(ms)}"]
def wait(ms): return [f"wait {int(ms)}"]
def shot(name): return [f"shot {name}"]
def rec(name): return [f"record @OUT/{name}.mp4", "wait 300"]
def stop(): return ["wait 300", "record stop"]
def key(k, after=250): return [f"key {k}", f"wait {after}"]
def typing(text, ms=62): return [f"typing {ms} {text}"]
def move(x, y, ms=None, bow=None):
    """The pointer travels to (x, y): duration follows Fitts's law (farther takes longer, never rushed)."""
    d = _dist(x, y)
    ms = ms or int(260 + 135 * math.log2(1 + d / 28))
    _at[:] = [x, y]
    return [f"glide {x:.0f} {y:.0f} {ms}" + (f" {bow}" if bow is not None else "")]
def click(x, y, pause=140, after=350, ms=None):
    """Travel, a beat to settle on the target, press."""
    return move(x, y, ms) + [f"wait {pause}", f"click {x:.0f} {y:.0f}", f"wait {after}"]
def dclick(x, y, after=500): return move(x, y) + ["wait 140", f"dclick {x:.0f} {y:.0f}", f"wait {after}"]
def hover(x, y, dwell=500): return move(x, y) + [f"wait {dwell}"]
def scroll(x, y, dy, ms=None):
    """A flick of dy points over the content under (x, y); positive reads on."""
    ms = ms or int(520 + abs(dy) * 0.9)
    return [f"scroll {x:.0f} {y:.0f} {dy:.0f} {ms}"]
def _curve(path, bow):
    """A smooth curve through the waypoints (Catmull-Rom), bowed sideways like a wrist's arc, densely sampled."""
    pts = [tuple(map(float, p)) for p in path]
    if len(pts) == 2:  # one leg: bend it through a point pushed off the straight line
        (x0, y0), (x1, y1) = pts; dx, dy = x1 - x0, y1 - y0
        pts = [pts[0], (x0 + dx * 0.45 - dy * bow, y0 + dy * 0.45 + dx * bow), pts[1]]
    ext = [pts[0]] + pts + [pts[-1]]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for k in range(12):
            t = k / 12; t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2 + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    out.append(pts[-1])
    return out


def drag(path, speed=None, hold=0., grab=150, settle=120, after=450, overshoot=0.05, bow=0.08):
    """A human drag: press, a beat for the item to lift, then one quick sweep along a gently curved path
    (fast out of the start, a long slow-down into the target: minimum-jerk timing over a Fitts's-law
    duration), a small overshoot past the target and a correction back, an optional hold over the target
    (e.g. `hold=0.6` for a folder to spring open), release. `speed` (pt/s) overrides the duration."""
    (x0, y0) = path[0]; xe, ye = path[-1]
    length = sum(math.dist(p, q) for p, q in zip(path, path[1:]))
    ms = int(length / speed * 1000) if speed else int(170 + 85 * math.log2(1 + length / 18))
    ms = max(260, ms)
    curve = _curve(path, bow)
    # overshoot: carry on past the target along the final direction, then come back
    fx, fy = curve[-2]; d = math.dist((fx, fy), (xe, ye)) or 1
    o = min(14, max(3, overshoot * length))
    ox, oy = xe + (xe - fx) / d * o, ye + (ye - fy) / d * o
    sweep = " ".join(f"{x:.1f} {y:.1f}" for x, y in curve[1:-1]) + f" {ox:.1f} {oy:.1f}"
    out = move(x0, y0) + [f"wait {grab}", f"down {x0:.0f} {y0:.0f}", "wait 90", f"dragpath {ms} {sweep}",
                          f"dragpath {int(150 + o * 6)} {xe:.1f} {ye:.1f}"]
    if hold: out += [f"wait {int(hold * 1000)}"]
    _at[:] = [xe, ye]
    return out + [f"wait {settle}", f"up {xe:.0f} {ye:.0f}", f"wait {after}"]


def drag_more(path, speed=520):
    """A further leg of a drag in progress (between a `down` and an `up` you write yourself)."""
    length = sum(math.dist(p, q) for p, q in zip(path, path[1:]))
    _at[:] = list(path[-1])
    return [f"dragpath {max(300, int(length / speed * 1000))} " + " ".join(f"{x:.0f} {y:.0f}" for x, y in path[1:])]
def search_open(title, settle=1800):
    """⌘J, type the title, Enter: opens a document without touching the sidebar."""
    return ["key cmd-j", "wait 450", f"typing 38 {title}", "wait 700", "key enter", f"wait {settle}"]
def home(): return ["click 66 66", "wait 900", f"move {_at[0]:.0f} {_at[1]:.0f}"]
def files_in(paths, frm, to, ms=900, hold=600):
    """Files dragged in from the Finder: appear at `frm` (usually a window edge), travel to `to`, drop."""
    _at[:] = list(to)
    return [f"move {frm[0]:.0f} {frm[1]:.0f}", f"filedrag {frm[0]:.0f} {frm[1]:.0f} " + "|".join(paths), "wait 120",
            f"fileglide {to[0]:.0f} {to[1]:.0f} {ms}", f"wait {hold}", f"filedrop {to[0]:.0f} {to[1]:.0f}", "wait 600"]
def emit(lines): print("\n".join(lines))
