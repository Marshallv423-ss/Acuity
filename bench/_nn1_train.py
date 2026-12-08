"""NN1 training (pre-registered in research/P17_RESEARCH.md): small residual restoration CNN, one cross-set fold.
usage: python _nn1_train.py <A|B> <C> [steps]  -> research/claude_nn1_<fold>_C<C>.pt"""
import sys, time
from pathlib import Path
import torch, torch.nn as nn, torch.nn.functional as F
import lpips

CACHE = Path(__file__).parent / "ext" / "v2_cache"
FOLDS = {"A": ("qrisp_test", "qrisp_train", "fh6_dev", "dev", "bsds_val", "gameir_train"),
         "B": ("qrisp_train2", "arm_nss", "val", "splat_dev", "srgd_test", "gameir_test")}
HELD_OUT = {"A": FOLDS["B"], "B": FOLDS["A"]}


class Net(nn.Module):
    def __init__(self, C):
        super().__init__()
        self.inp = nn.Conv2d(3, C, 3, padding=1)
        self.mid = nn.ModuleList(nn.Conv2d(C, C, 3, padding=1) for _ in range(4))
        self.out = nn.Conv2d(C, 3, 3, padding=1)
        nn.init.zeros_(self.out.weight); nn.init.zeros_(self.out.bias)

    def forward(self, x):
        h = self.inp(x)
        for m in self.mid: h = m(F.relu(h))
        return self.out(F.relu(h))


def apply(net, x, alpha=1.0):
    return (x + alpha * net(x)).clamp(0, 1)


def load_sets(names):
    out = []
    for n in names:
        for _, x, r in torch.load(CACHE / f"{n}.pt"): out.append((n, x, r))
    return out


def main(fold, C, steps=4000):
    torch.manual_seed(0)
    items = load_sets(FOLDS[fold]); by_set = {}
    for n, x, r in items: by_set.setdefault(n, []).append((x, r))
    names = list(by_set)
    net = Net(C).cuda(); opt = torch.optim.Adam(net.parameters(), 2e-4)
    lp = lpips.LPIPS(net="alex", verbose=False).cuda().eval()
    for p in lp.parameters(): p.requires_grad_(False)
    t0 = time.time(); B, P = 16, 128; run = 0.0
    for step in range(1, steps + 1):
        xs, rs = [], []
        for _ in range(B):
            n = names[torch.randint(len(names), (1,)).item()]
            x, r = by_set[n][torch.randint(len(by_set[n]), (1,)).item()]
            i = torch.randint(x.shape[0], (1,)).item(); H, W = x.shape[-2:]
            y0, x0 = torch.randint(H - P + 1, (1,)).item(), torch.randint(W - P + 1, (1,)).item()
            a, b = x[i, :3, y0:y0 + P, x0:x0 + P], r[i, :3, y0:y0 + P, x0:x0 + P]
            if torch.rand(1) < 0.5: a, b = a.flip(-1), b.flip(-1)
            if torch.rand(1) < 0.5: a, b = a.flip(-2), b.flip(-2)
            xs.append(a); rs.append(b)
        x = torch.stack(xs).cuda().float(); r = torch.stack(rs).cuda().float()
        y = apply(net, x)
        loss = lp(2 * y - 1, 2 * r - 1).mean() + 0.5 * (y - r).abs().mean()
        opt.zero_grad(); loss.backward(); opt.step()
        run = 0.98 * run + 0.02 * float(loss) if step > 1 else float(loss)
        if step % 250 == 0: print(f"fold {fold} C{C} step {step} loss {run:.4f} {time.time() - t0:.0f}s", flush=True)
    out = Path(__file__).parent / "research" / f"claude_nn1_{fold}_C{C}.pt"
    torch.save({"C": C, "fold": fold, "state": net.state_dict()}, out); print("saved", out)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 4000)
