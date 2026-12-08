"""Full-reference video quality metrics for the temporal evidence line (evaluation tools only; not redistributed).
- ColorVideoVDP (Mantiuk et al., SIGGRAPH 2024; MIT; bench/ext/cvvdp @ 5dc1e27a): JOD (higher = better, 10 = identical),
  display 'standard_fhd' (24" 1080p, 200 cd/m^2, office light, 2 x display height), sRGB input in [0, 1].
- CGVQM (Jindal et al., CGF 2025; Apache-2.0; bench/ext/cgvqm_code @ c4f1222c): quality 0-100 (higher = better),
  calibrated on rendering distortions (CGVQD). CGVQM-5 = the authors' stronger variant; mean patch pooling.
Both are called on tensors directly (no video encoding). The CGVQM weight pickles hold only tensors; they are loaded with
an unpickler that admits only torch tensor rebuild functions and OrderedDict.
usage (library): cvvdp_jod(test, ref, fps), cgvqm_q(test, ref, kind) with test, ref = [T, 3, H, W] float in [0, 1]."""
import io, pickle, sys, types
from pathlib import Path
import torch

EXT = Path(__file__).parent / "ext"
_cache = {}


def _cvvdp():
    if "cvvdp" not in _cache:
        if "pycvvdp" not in sys.modules:  # bypass the package __init__ (file I/O and ML variants need extra packages)
            pkg = types.ModuleType("pycvvdp"); pkg.__path__ = [str(EXT / "cvvdp" / "pycvvdp")]; sys.modules["pycvvdp"] = pkg
        from pycvvdp.cvvdp_metric import cvvdp
        _cache["cvvdp"] = cvvdp(display_name="standard_fhd", quiet=True, device=torch.device("cuda"))
    return _cache["cvvdp"]


@torch.inference_mode()
def cvvdp_jod(test, ref, fps=60.0):
    q, _ = _cvvdp().predict(test.float().clamp(0, 1), ref.float().clamp(0, 1), dim_order="FCHW", frames_per_second=fps)
    return float(q)


class _SafeUnpickler(pickle.Unpickler):
    OK = {("torch._utils", "_rebuild_tensor_v2"), ("torch.storage", "_load_from_bytes"), ("collections", "OrderedDict")}

    def find_class(self, module, name):
        if (module, name) not in self.OK: raise pickle.UnpicklingError(f"blocked {module}.{name}")
        return super().find_class(module, name)


def _cgvqm(kind):
    key = f"cgvqm{kind}"
    if key not in _cache:
        root = EXT / "cgvqm_code"
        if str(root) not in sys.path: sys.path.insert(0, str(root))
        sys.modules.setdefault("av", types.ModuleType("av"))  # only its video file I/O imports av; tensors are passed directly
        from utils import resnet18
        import cgvqm as cg
        model = resnet18.r3d_18(weights=resnet18.R3D_18_Weights.DEFAULT).cuda()
        model.__class__ = cg.CGVQM
        n = {2: 3, 5: 6}[kind]
        model.num_layers = n; model.chns = [3, 64, 64, 128, 256, 512][:n]
        with open(root / "weights" / f"cgvqm-{kind}.pickle", "rb") as fp: wo, ao = _SafeUnpickler(fp).load()
        assert sum(model.chns) == wo.shape[1]
        model.register_parameter("feature_weights", torch.nn.Parameter(wo.cuda()))
        model.register_parameter("alpha", torch.nn.Parameter(ao.cuda()))
        model.eval(); _cache[key] = model
    return _cache[key]


@torch.inference_mode()
def cgvqm_q(test, ref, kind=5, patch_scale=4):
    """Mirrors cgvqm.run_cgvqm (mean pooling) with one temporal clip = the whole sequence."""
    import torchvision.transforms.functional as TF
    model = _cgvqm(kind)
    norm = lambda v: TF.normalize(v.float(), mean=(0.43216, 0.394666, 0.37645), std=(0.22803, 0.22145, 0.216989)).permute(1, 0, 2, 3)[None]
    D, R = norm(test), norm(ref)
    T, H, W = D.shape[2:]
    ps = (H // patch_scale, W // patch_scale)
    errs = []
    for h in range(0, H - ps[0] + 1, ps[0]):
        for w in range(0, W - ps[1] + 1, ps[1]):
            q, _ = model.feature_diff(D[..., h:h + ps[0], w:w + ps[1]].cuda(), R[..., h:h + ps[0], w:w + ps[1]].cuda())
            errs.append(q)
    return float(100 - torch.stack(errs).mean())
