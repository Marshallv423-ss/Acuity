"""H4: fine-pattern (Nyquist) protection operating point after P6/P7, HQ and Lite. -> research/claude_h4_{split}.json"""
import sys
from candidate_ref import Controls, spatial
from eval_global import run
which = sys.argv[1]
cands = {"input": lambda x: x}
for name, fast in (("HQ", False), ("Lite", 2)):
    for st in (0.45, 0.6, 0.73, 0.85):
        cands[f"{name} st{st}"] = (lambda f, s: (lambda x: spatial(x, Controls(stability=s), f)))(fast, st)
run(which, 40, cands, out=f"research/claude_h4_{which}.json")
