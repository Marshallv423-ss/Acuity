"""O2: per-family oracle selection among every candidate built so far (sets j1 sl sp f2 e1 b1 t1 ab1 it1 it2e) on the
eight sets they all cover. Upper bound for any per-frame selector over those candidates; also counts how often each wins.
-> research/claude_p17o_oracle_sel.json"""
import json, re
import numpy as np
from _p17y_evidence import table, KEYS

SETS = {"j1": "p17y", "sl": "p17y", "sp": "p17y", "f2": "p17y", "e1": "p17e", "b1": "p17m", "t1": "p17t", "ab1": "p17t", "it1": "p17t", "it2e": "p17t"}
SPLITS = ("qrisp_test", "arm_nss", "val", "dev", "fh6_dev", "bsds_val", "splat_dev", "srgd_test")
K = [f"{a}{b}" for a, b in KEYS]
rel = {}  # (split, fam, key) -> {cand: rel}
for st, pre in SETS.items():
    for sp in SPLITS:
        p = f"research/claude_{pre}_{st}_{sp}.json"
        d = json.load(open(p)); first = next(iter(next(iter(d.values())).values()))
        cands = sorted({re.match(r"(.+) S[\d.]+$", n).group(1) for n in first if re.match(r"(.+) S[\d.]+$", n)} - {"P15 HQ", "P15 Lite"})
        for c, v in table(p, cands).items():
            for k, fams in v.items():
                for f, x in fams.items(): rel.setdefault((sp, f, k), {})[f"{st}:{c}"] = x["rel"]
out = {}; wins = {}
for sp in SPLITS:
    fams = sorted({f for (s, f, k) in rel if s == sp})
    row = []
    for k in K:
        best = [min(0.0, min(rel[(sp, f, k)].values())) for f in fams if (sp, f, k) in rel]
        for f in fams:
            if (sp, f, k) in rel:
                c, v = min(rel[(sp, f, k)].items(), key=lambda t: t[1])
                if v < 0: wins[c] = wins.get(c, 0) + 1
        row.append(float(np.mean(best)))
    out[sp] = dict(zip(K, row))
    print(f"{sp:12s} oracle " + " ".join(f"{v:+5.1f}" for v in row))
print("mean        oracle " + " ".join(f"{np.mean([out[s][k] for s in SPLITS]):+5.1f}" for k in K))
print("wins:", sorted(wins.items(), key=lambda t: -t[1])[:15])
json.dump({"per_set": out, "wins": wins}, open("research/claude_p17o_oracle_sel.json", "w"), indent=1)


def ranking():
    cands = sorted({c for v in rel.values() for c in v})
    res = []
    for c in cands:
        per = {sp: [np.mean([rel[(s, f, k)][c] for (s, f, kk) in rel if s == sp and kk == k and c in rel[(s, f, k)]] or [np.nan]) for k in K] for sp in SPLITS}
        a = np.array(list(per.values()))
        res.append((float(np.nanmean(a)), float(np.nanmax(a)), c, np.nanmean(a, 0), np.nanmax(a, 0)))
    for m, w, c, mk, wk in sorted(res)[:12]:
        print(f"{c:22s} mean {m:+5.2f} worst-set {w:+5.2f} | per key mean " + " ".join(f"{v:+.2f}" for v in mk) + " worst " + " ".join(f"{v:+.2f}" for v in wk))


ranking()
