import json, sys, numpy as np
runs = {t: json.load(open(f'research/claude_test_motion_{t}.json')) for t in sys.argv[1:]}
keys = sorted(set.intersection(*[set(r) for r in runs.values()]))
for metric in ('motion_compensated', 'flicker', 'lpips'):
    print(f"== {metric} (mean over {len(keys)} scenarios)")
    for t, r in runs.items():
        methods = r[keys[0]].keys()
        print(f"  [{t}] " + "  ".join(f"{m}={np.mean([np.mean(r[k][m][metric]) for k in keys]):.3f}" for m in methods))
