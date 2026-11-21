#!/usr/bin/env python3
"""colorstats.py <image>... — the same colour statistics measured on the Settle reference (CIELAB):
L percentiles 5/25/50/75/95 and std, chroma percentiles 25/50/75/95, mean a*b*, share of chromatic pixels per 30° hue bin."""
import sys, numpy as np
from PIL import Image
def lab(rgb):
    c = rgb / 255.; c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ M.T / np.array([0.95047, 1, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)
def stats(path):
    im = np.asarray(Image.open(path).convert('RGB').resize((200, 112)), float)
    L, a, b = np.moveaxis(lab(im).reshape(-1, 3), 1, 0); C = np.hypot(a, b)
    h = (np.degrees(np.arctan2(b, a)) + 360) % 360
    bins = [round(float(((C > 12) & (h >= k * 30) & (h < k * 30 + 30)).mean() * 100)) for k in range(12)]
    p = lambda x, q: int(round(np.percentile(x, q)))
    return dict(L=[p(L, q) for q in (5, 25, 50, 75, 95)], Lsd=int(L.std()), C=[p(C, q) for q in (25, 50, 75, 95)], ab=[int(a.mean()), int(b.mean())], hue30=bins)
if __name__ == '__main__':
    for f in sys.argv[1:]: print(f.split('/')[-1], stats(f))
