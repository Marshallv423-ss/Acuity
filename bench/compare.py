from optimize import report
from methods import BASELINES
report('identity', lambda x: x)
for name, (fn, p, vals, kw) in BASELINES.items():
    if name in ('CAS_c0',): continue
    for v in vals:
        report(f"{name} {p}={v}", lambda x, fn=fn, p=p, v=v, kw=kw: fn(x, **{p: v}, **kw))
