"""O4: best-achievable LPIPS with interpolation: per item (clip/tile group) and method, LPIPS vs g_mid over the Strength
grid; parabola through the discrete minimum and its two neighbours (vertex if inside, else the discrete minimum); edge
minima are flagged. Relative to P16 per family, set means. usage: python _p17o_bestfit.py "<cand1>,<cand2>" files..."""
import json, re, sys
import numpy as np


def vmin(pts):
    pts = sorted(pts); g = np.array([p[0] for p in pts]); l = np.array([p[1] for p in pts]); i = int(l.argmin())
    if i == 0 or i == len(l) - 1: return float(l[i]), True
    A = np.polyfit(g[i - 1:i + 2], l[i - 1:i + 2], 2)
    if A[0] <= 0: return float(l[i]), False
    gv = -A[1] / (2 * A[0]); return float(min(l[i], np.polyval(A, np.clip(gv, g[i - 1], g[i + 1])))), False


def table(path, cands, base="P15 HQ"):
    d = json.load(open(path)); out = {}
    for fam, items in d.items():
        if not isinstance(items, dict): continue
        acc = {}
        for it, rows in items.items():
            if not isinstance(rows, dict): continue
            cur = {}
            for n, r in rows.items():
                m = re.match(r"(.+) S[\d.]+$", n)
                if m and isinstance(r, dict) and "lpips" in r: cur.setdefault(m.group(1), []).append((r["g_mid"], r["lpips"]))
            if base not in cur: continue
            b, be = vmin(cur[base])
            for c in cands:
                if c in cur: v, ce = vmin(cur[c]); acc.setdefault(c, []).append((100 * (v / b - 1), be or ce))
        for c, v in acc.items(): out.setdefault(c, {})[fam] = (float(np.mean([x[0] for x in v])), sum(x[1] for x in v), len(v))
    return out


if __name__ == "__main__":
    cands = sys.argv[1].split(","); res = {}
    for p in sys.argv[2:]:
        t = table(p, cands); name = p.replace("\\", "/").split("/")[-1][:-5]; res[name] = t
        print(f"{name:34s} " + " | ".join(f"{c}: {np.mean([v[0] for v in t[c].values()]):+.2f}% (edge {sum(v[1] for v in t[c].values())}/{sum(v[2] for v in t[c].values())})" for c in cands if c in t))
    json.dump(res, open("research/claude_p17o_bestfit_" + "_".join(c.replace(" ", "") for c in cands) + ".json", "w"), indent=1)
