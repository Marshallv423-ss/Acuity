import sys, candidate_ref as cr
from candidate_ref import Controls, spatial
from eval_global import run
def mk(samples):
    def fn(x):
        old = cr.SAMPLES; cr.SAMPLES = samples
        try: return spatial(x, Controls(), False)
        finally: cr.SAMPLES = old
    return fn
c = {"rook8": mk(tuple(enumerate(cr.ROOK))), "s4": mk(((0, 1), (3, 5), (4, 2), (7, 6))), "s2": mk(((1, 2), (5, 6)))}
run(sys.argv[1], 40, c)
