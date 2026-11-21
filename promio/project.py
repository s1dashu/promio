"""A Promio project is a folder with promio.json. Everything else is found from it.

promio.json (paths relative to the file):
{
  "name": "quiet-md",
  "brand": {"name": "Quiet.md", "icon": "icon.png", "endSub": "Free & open source · quiet.md"},
  "paths": {"films": "films", "tracks": "tracks", "public": "public", "takes": "takes", "work": "work", "out": "out",
            "grades": "grades.json", "refs": "refs"},
  "capture": {                       # how takes are recorded (see capture.py)
    "adapter": "gpui-devtools",      # the app's scripted driver, lockstep recording
    "bin": "bin/quiet_md-devtools",
    "library": "work/lib-base",      # copied (copy-on-write) for every take
    "window": [1440, 900],
    "env": {"QUIET_MD_HOME": "{lib}"}
  },
  "fps": 60
}
"""
import json, os, pathlib, sys

DEFAULT_PATHS = {'films': 'films', 'tracks': 'tracks', 'public': 'public', 'takes': 'takes', 'work': 'work',
                 'out': 'out', 'grades': 'grades.json', 'refs': 'refs'}


class Project:
    def __init__(self, root):
        self.root = pathlib.Path(root).resolve()
        self.conf = json.loads((self.root / 'promio.json').read_text())
        paths = {**DEFAULT_PATHS, **self.conf.get('paths', {})}
        self.p = {k: (self.root / v).resolve() for k, v in paths.items()}
        self.brand = self.conf.get('brand', {'name': self.conf.get('name', '')})
        self.capture = self.conf.get('capture', {})
        self.fps = self.conf.get('fps', 60)

    def __getattr__(self, k):
        if k in ('films', 'tracks', 'public', 'takes', 'work', 'out', 'grades', 'refs'): return self.p[k]
        raise AttributeError(k)

    def film_path(self, fid): return self.films / f'{fid}.json'

    def film(self, fid):
        p = self.film_path(fid)
        if not p.exists():
            have = ', '.join(sorted(x.stem for x in self.films.glob('*.json')))
            sys.exit(f'promio: no film {fid!r} ({p}); films here: {have or "none"}')
        return json.loads(p.read_text())

    def save_film(self, film):
        self.film_path(film['id']).write_text(json.dumps(film, indent=1, ensure_ascii=False))

    def tracks_of(self, fid):
        p = self.tracks / f'{fid}.json'
        return json.loads(p.read_text()) if p.exists() else {}

    def save_tracks(self, fid, tracks):
        self.tracks.mkdir(parents=True, exist_ok=True)
        (self.tracks / f'{fid}.json').write_text(json.dumps(tracks, separators=(',', ':')))

    def rel(self, p):
        try: return str(pathlib.Path(p).resolve().relative_to(pathlib.Path.cwd()))
        except ValueError: return str(p)


def find(start=None):
    env = os.environ.get('PROMIO_PROJECT')
    if env: return Project(env)
    d = pathlib.Path(start or os.getcwd()).resolve()
    for p in [d, *d.parents]:
        if (p / 'promio.json').exists(): return Project(p)
    sys.exit('promio: no promio.json here or above (run `promio init`, or set PROMIO_PROJECT)')
