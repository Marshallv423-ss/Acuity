"""RTI/RGA static cost baseline of Acuity.fx across tiers, modes, paths and colour spaces.
fxstat (SPIR-V, optimised, RGA ISA for each --asic) and fxstat --dxbc (d3dcompiler_47, -O3 = ReShade runtime), each in
performance mode (uniforms baked) and normal mode. Tools: bench/build_rti.bat, bench/ext/rga (RGA 2.15). The external
tools are only invoked, never modified.

Orchestration (2026-12-02):
- Compilation-equivalence cache: each RGA run is keyed by the SPIR-V that fxstat generates for that configuration and
  mode (`fxstat --dump`, ~0.1 s; the same bytes fxstat hands to RGA), plus the fxstat binary hash and version, the RGA
  version, the ASIC and the flags. Identical generated code means an identical RGA result, so a cached result is reused
  only on a byte-identical compiler output, never on a source-text comparison. Cache: bench/ext/rti-cache/rga.json
  (machine-specific, ignored). The exact source SHA-256 is still recorded in every output.
- Incremental and resumable: the cache and a partial output ("complete": false) are written after every finished run;
  rerunning the same command resumes from the cache.
- Parallel RGA runs (--jobs, default 4; fxstat uses a unique temporary directory per run), per-run timeout with one
  retry (--timeout), live progress with ETA. DXBC runs (~0.3 s) are not cached.
- --seed old.json [...]: import an earlier result into the cache if its source file is found on disk by SHA-256 (the
  keys are recomputed from that file, so only compile-equivalent results are imported).

usage: python _rti_baseline.py [out.json] [fx] [--jobs N] [--timeout S] [--no-cache] [--seed old.json ...]
       (defaults: research/claude_rti_baseline_p11.json, ../Acuity.fx)"""
import argparse, hashlib, json, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FXSTAT, RGA = ROOT / "ext/rti-bin/fxstat.exe", ROOT / "ext/rga/rga.exe"
CACHE = ROOT / "ext/rti-cache/rga.json"
ASICS = ("gfx1100", "gfx1201")  # RDNA3, RDNA4 (RGA 2.15 vk-spv-offline lists only gfx11xx/gfx12xx)
MODES = (("perf", []), ("normal", ["--no-performance-mode"]))

CONFIGS = {f"{t} A{a}": {"ACUITY_FAST": f, "ACUITY_ADAPTIVE": a} for t, f in (("HQ", 0), ("Fast", 1), ("Lite", 2)) for a in (0, 1, 2)}
CONFIGS.update({"HQ A1 compute": {"ACUITY_COMPUTE": 1}, "HQ A1 temporal": {"ACUITY_TEMPORAL": 1},
                "Lite A1 temporal": {"ACUITY_FAST": 2, "ACUITY_TEMPORAL": 1}})
for cs, n in (("scRGB", 2), ("PQ", 3), ("HLG", 4)):
    CONFIGS[f"HQ A1 {cs}"] = {"BUFFER_COLOR_SPACE": n}; CONFIGS[f"Lite A1 {cs}"] = {"ACUITY_FAST": 2, "BUFFER_COLOR_SPACE": n}
# P20 made ACUITY_TEMPORAL default to 1: every configuration names its path explicitly, so the spatial rows stay spatial
# (identical SPIR-V, and so cache hits, for P19 and earlier, whose default was 0).
for defs in CONFIGS.values():
    defs.setdefault("ACUITY_TEMPORAL", 0)
CONFIGS["HQ A1 scRGB temporal"] = {"BUFFER_COLOR_SPACE": 2, "ACUITY_TEMPORAL": 1}
SEARCH = ("../Acuity.fx", "baselines/*.fx", "experimental/*.fx", "ext/opt/*.fx")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tool_versions():
    out = lambda *a: subprocess.run([str(x) for x in a], capture_output=True, text=True).stdout.strip()
    return {"fxstat": out(FXSTAT, "--version"), "fxstat_sha256": sha256(FXSTAT),
            "rga": (out(RGA, "--version").splitlines() or ["?"])[0]}


def defines(defs):
    return sum((["-D", f"{k}={v}"] for k, v in defs.items()), [])


def run(fx, defs, extra, timeout, retries=1):
    cmd = [str(FXSTAT), "--json", *extra, *defines(defs), str(fx)]
    for attempt in range(retries + 1):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            if attempt == retries: return {"error": f"timeout after {timeout} s ({retries + 1} attempts)"}
            continue
        if p.returncode != 0:
            if attempt == retries: return {"error": (p.stderr or p.stdout)[-2000:]}
            continue
        d = json.loads(p.stdout)
        return {e["name"]: {k: e[k] for k in ("tex", "alu", "total", "alu_lanes", "trans_lanes") if k in e} | ({"isa": e["isa"]} if "isa" in e else {})
                for e in d["entry_points"]}


def spirv_key(fx, defs, mflag, asic, versions):
    """Hash of the SPIR-V fxstat generates (and would hand to RGA) for this configuration, plus tools, ASIC, flags."""
    with tempfile.TemporaryDirectory() as d:
        p = subprocess.run([str(FXSTAT), "--json", *mflag, *defines(defs), "--dump", d, str(fx)], capture_output=True, text=True, timeout=120)
        if p.returncode != 0: return None
        files = sorted(Path(d).glob("*.spv"))
        if not files: return None
        h = hashlib.sha256()
        for f in files: h.update(f.name.encode() + b"\0" + f.read_bytes())
    h.update(json.dumps({"tools": versions, "asic": asic, "flags": mflag, "rga_flag": True}, sort_keys=True).encode())
    return h.hexdigest()


def load_cache():
    return json.loads(CACHE.read_text()) if CACHE.exists() else {}


def save_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_text(json.dumps(obj, indent=1)); tmp.replace(path)


def seed(old_json, cache, versions):
    old = json.loads(Path(old_json).read_text())
    src = next((p for pat in SEARCH for p in sorted(ROOT.glob(pat)) if sha256(p) == old.get("sha256")), None)
    if src is None:
        print(f"seed {old_json}: no file on disk with SHA-256 {str(old.get('sha256'))[:8]}; skipped"); return 0
    n = 0
    for name, r in old.get("configs", {}).items():
        if name not in CONFIGS: continue
        for mode, mflag in MODES:
            for asic in old.get("asics", ASICS):
                res = r.get(f"spirv {mode} {asic}")
                if not res or "error" in res: continue
                key = spirv_key(src, CONFIGS[name], mflag, asic, versions)
                if key and key not in cache: cache[key] = res; n += 1
    print(f"seed {old_json}: {n} runs imported from {src.name}")
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default=str(ROOT / "research/claude_rti_baseline_p11.json"))
    ap.add_argument("fx", nargs="?", default=str(ROOT.parent / "Acuity.fx"))
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--timeout", type=float, default=600)
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--seed", nargs="*", default=[])
    a = ap.parse_args()
    out, fx = Path(a.out), Path(a.fx).resolve()
    versions = tool_versions()
    cache = {} if a.no_cache else load_cache()
    for s in a.seed:
        if seed(s, cache, versions): save_json(CACHE, cache)
    res = {"fx": fx.name, "sha256": sha256(fx), "tools": versions, "fxstat": "rti 11e4e05d, reshade v6.8.0, MSVC build",
           "rga": "2.15", "asics": ASICS, "complete": False, "configs": {name: {} for name in CONFIGS}, "keys": {}}
    t0 = time.time()
    for name, defs in CONFIGS.items():  # DXBC: cheap, always run
        for mode, mflag in MODES:
            res["configs"][name][f"dxbc {mode}"] = run(fx, defs, mflag + ["--dxbc", "--dxbc-compiler", "d3dcompiler"], a.timeout)
    todo, hits = [], 0
    for name, defs in CONFIGS.items():
        for mode, mflag in MODES:
            for asic in ASICS:
                slot = f"spirv {mode} {asic}"
                key = spirv_key(fx, defs, mflag, asic, versions)
                res["keys"][f"{name} | {slot}"] = key
                if key and key in cache: res["configs"][name][slot] = cache[key]; hits += 1
                else: todo.append((name, slot, defs, mflag, asic, key))
    res["cache_hits"] = hits
    print(f"{len(CONFIGS)} configs, {hits + len(todo)} RGA runs: {hits} from cache, {len(todo)} to run with {a.jobs} jobs "
          f"(DXBC and keys {time.time() - t0:.1f} s)", flush=True)
    save_json(out, res)
    done, t1 = 0, time.time()
    with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        futs = {ex.submit(run, fx, defs, mflag + ["--rga", str(RGA), "--asic", asic], a.timeout): (name, slot, key)
                for name, slot, defs, mflag, asic, key in todo}
        for f in as_completed(futs):
            name, slot, key = futs[f]; r = f.result(); done += 1
            res["configs"][name][slot] = r
            entry_error = any(isinstance(v, dict) and "error" in v.get("isa", {}) for v in r.values() if isinstance(v, dict))
            if key and "error" not in r and not entry_error and not a.no_cache: cache[key] = r; save_json(CACHE, cache)
            save_json(out, res)
            el = time.time() - t1
            print(f"[{done}/{len(todo)}] {name} | {slot}: {'ERROR ' + r['error'][:80] if 'error' in r else 'ok'} "
                  f"({el:.0f} s, ETA {el / done * (len(todo) - done):.0f} s)", flush=True)
    res["complete"] = True; res["elapsed_s"] = round(time.time() - t0, 1)
    save_json(out, res)
    for name in CONFIGS:
        r = res["configs"][name].get(f"spirv perf {ASICS[0]}", {})
        main = {k: v for k, v in r.items() if "PS" in k or "CS" in k} if "error" not in r else r
        print(name, {k: (v["isa"]["cost"], v["isa"]["vmem"], v["isa"]["vgprs"]) if isinstance(v, dict) and "cost" in v.get("isa", {}) else v for k, v in main.items()}, flush=True)
    errors = [f"{n} | {s}" for n, c in res["configs"].items() for s, r in c.items()
              if "error" in r or any(isinstance(v, dict) and "error" in v.get("isa", {}) for v in r.values() if isinstance(v, dict))]
    print(f"done in {res['elapsed_s']} s; {hits} cached, {len(todo)} run, {len(errors)} errors", *errors[:10], sep="\n")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
