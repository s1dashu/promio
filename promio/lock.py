"""One take and one render at a time on this machine, whoever asks (several agents may work in parallel):
a lock directory with the holder's pid; a stale lock (dead pid) is taken over."""
import contextlib, os, pathlib, sys, time

ROOT = pathlib.Path(os.environ.get('PROMIO_LOCKS', pathlib.Path.home() / '.cache' / 'promio'))


def _alive(pid):
    try: os.kill(pid, 0); return True
    except (OSError, ValueError): return False


@contextlib.contextmanager
def held(name):
    d = ROOT / f'{name}.lock'; ROOT.mkdir(parents=True, exist_ok=True)
    told = False
    while True:
        try:
            d.mkdir(); (d / 'pid').write_text(str(os.getpid())); break
        except FileExistsError:
            try: pid = int((d / 'pid').read_text())
            except (OSError, ValueError): pid = 0
            if pid and not _alive(pid):
                for f in d.iterdir(): f.unlink()
                d.rmdir(); continue
            if not told: print(f'  (waiting: another {name} is running, pid {pid})', file=sys.stderr, flush=True); told = True
            time.sleep(3)
    try: yield
    finally:
        try:
            for f in d.iterdir(): f.unlink()
            d.rmdir()
        except OSError: pass
