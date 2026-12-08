"""NN1 held-out scoring (pre-registered): each fold's models on the sets that fold never trained on, at an alpha grid,
next to P16's strength grid; metrics as _ng_eval (NG_DISTS=1). Output research/claude_nn1_<set>.json (one per held-out set).
usage: python _nn1_score.py"""
import os
from pathlib import Path
import torch
import _ng_eval, ng_sets, v2_sets  # noqa: F401
import ng_proto as ng
from _nn1_train import Net, apply, HELD_OUT, CACHE

ALPHAS = (0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0)
R = Path(__file__).parent / "research"


def cands(fold):
    c = {f"P15 HQ S{S}": ng.p15(S) for S in v2_sets.S_GRID}
    for C in (8, 16):
        ck = torch.load(R / f"claude_nn1_{fold}_C{C}.pt"); net = Net(C).cuda().eval(); net.load_state_dict(ck["state"])
        for a in ALPHAS: c[f"NN1 C{C} S{a}"] = (lambda net, a: lambda x: apply(net, x[:, :3].float(), a))(net, a)
    return c


if __name__ == "__main__":
    os.environ.setdefault("NG_DISTS", "1"); os.environ.setdefault("NG_CHUNK", "4")
    for fold, sets in HELD_OUT.items():
        ng_sets.SETS[f"nn1{fold}"] = (lambda fold: lambda: cands(fold))(fold)
        for s in sets:
            items = torch.load(CACHE / f"{s}.pt")
            _ng_eval.data = lambda split, items=items: ((g, x.cuda().float(), r.cuda().float()) for g, x, r in items)
            _ng_eval.main(s, str(R / f"claude_v2_nn1_{s}.json"), f"nn1{fold}"); print("done", fold, s, flush=True)
