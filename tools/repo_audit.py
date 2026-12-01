"""Acuity repository audit: file sizes, generated artifacts, secrets, ignore-rule drift and repository size.

Usage (from anywhere inside the repository):
  python tools/repo_audit.py            full report on tracked and untracked (non-ignored) files
  python tools/repo_audit.py --staged   pre-commit check of the staged snapshot
  python tools/repo_audit.py --push     pre-push check; reads the hook's ref lines from stdin
  python tools/repo_audit.py --deep     full report plus unreachable-object accounting (slow on large .git)

Exit status 1 means a blocking problem: a file of 100 MiB or more, a likely secret, or a generated
artifact about to be committed or pushed. Files over 10 MiB only warn. The script never modifies the
repository; it only runs read-only git commands.
"""
import argparse
import fnmatch
import os
import re
import subprocess
import sys

WARN = int(float(os.environ.get("ACUITY_AUDIT_WARN_MIB", 10)) * 1024 * 1024)  # overrides exist only for self-tests
BLOCK = int(float(os.environ.get("ACUITY_AUDIT_BLOCK_MIB", 100)) * 1024 * 1024)
TREE_BUDGET = 100 * 1024 * 1024
SCAN_LIMIT = 2 * 1024 * 1024  # secret scan reads text blobs up to this size
ZERO = "0" * 40

GENERATED = [  # paths that should never be committed (keep in step with .gitignore)
    "bench/ext/*", "*/__pycache__/*", "__pycache__/*", "*.pyc", "*.pyo", "*.exe", "*.dll", "*.lib", "*.obj",
    "*.pdb", "*.ilk", "*.exp", "*.cso", "*.dxbc", "*.dxil", "*.spv", "*.f32", "*.zip", "*.7z", "*.rar",
    "*.tar", "*.tar.*", "*.tgz", "*.whl", "*.pth", "*.pt", "*.ckpt", "*.onnx", "*.safetensors", "*.npz",
    ".venv/*", "venv/*", "*/.venv/*", ".env", ".env.*", "*.dmp", "bench/research/native/*",
    "bench/research/reproduced/*", "bench/build/*.exe", "bench/gpu/*.f32",
]
ALLOWED_ENV = (".env.example", ".env.sample", ".env.template")

SECRETS = [
    ("private key", re.compile(rb"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY")),
    ("AWS access key", re.compile(rb"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(rb"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{36,}\b|\bgithub_pat_[A-Za-z0-9_]{40,}")),
    ("Slack token", re.compile(rb"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("API key (sk-)", re.compile(rb"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{24,}")),
    ("Google API key", re.compile(rb"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("credential assignment", re.compile(
        rb"(?i)\b(?:password|passwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\b\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']")),
]


def git(*args, data=None, check=True):
    r = subprocess.run(["git", *args], input=data, capture_output=True, check=False)
    if check and r.returncode:
        sys.exit(f"repo_audit: git {' '.join(args)} failed: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def lines(out):
    return [l for l in out.decode("utf-8", errors="replace").split("\n") if l]


def mib(n):
    return f"{n / 1048576:.1f} MiB"


def generated(path):
    p = path.replace("\\", "/")
    if os.path.basename(p) in ALLOWED_ENV:
        return False
    return any(fnmatch.fnmatch(p, g) for g in GENERATED)


def blob_sizes(objects):
    """{object id: size} via one cat-file batch."""
    if not objects:
        return {}
    out = git("cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)", data="\n".join(objects).encode())
    sizes = {}
    for l in lines(out):
        parts = l.split()
        if len(parts) == 3 and parts[1] == "blob":
            sizes[parts[0]] = int(parts[2])
    return sizes


def scan_secret(data):
    if b"\0" in data[:8000]:
        return []
    return [name for name, rx in SECRETS if rx.search(data)]


class Report:
    def __init__(self):
        self.block, self.warn = [], []

    def finish(self, title):
        for w in self.warn:
            print(f"WARN  {w}")
        for b in self.block:
            print(f"BLOCK {b}")
        print(f"{title}: {len(self.block)} blocking, {len(self.warn)} warnings")
        return 1 if self.block else 0


def check_entries(rep, entries, read):
    """entries: [(path, size, object or None)]; read(path, object) -> bytes."""
    for path, size, obj in entries:
        if size >= BLOCK:
            rep.block.append(f"{path} is {mib(size)} (limit {mib(BLOCK)})")
        elif size > WARN:
            rep.warn.append(f"{path} is {mib(size)} (over {mib(WARN)})")
        if generated(path):
            rep.block.append(f"{path} looks like a generated or local-only file")
        if size <= SCAN_LIMIT:
            hits = scan_secret(read(path, obj))
            if hits:
                rep.block.append(f"{path}: possible {', '.join(hits)}")


def staged():
    rep = Report()
    entries = []
    raw =git("diff", "--cached", "--name-only", "--no-renames", "-z", "--diff-filter=ACMRT").split(b"\0")
    paths = [p.decode("utf-8", errors="replace") for p in raw if p]
    if paths:
        idx = {}
        for l in lines(git("ls-files", "-s", "-z", "--", *paths).replace(b"\0", b"\n")):
            meta, path = l.split("\t", 1)
            idx[path] = meta.split()[1]
        sizes = blob_sizes(list(idx.values()))
        entries = [(p, sizes.get(idx.get(p, ""), 0), idx.get(p)) for p in paths if p in idx]
    check_entries(rep, entries, lambda p, o: git("cat-file", "blob", o))
    for p in lines(git("ls-files", "-ci", "--exclude-standard")):
        rep.warn.append(f"{p} is tracked but matches .gitignore (not untracked automatically)")
    return rep.finish(f"pre-commit audit of {len(entries)} staged files")


def push():
    rep = Report()
    seen = set()
    for l in sys.stdin.read().splitlines():
        parts = l.split()
        if len(parts) != 4 or parts[1] == ZERO:
            continue
        local, remote = parts[1], parts[3]
        rng = [local, "--not", "--remotes"] if remote == ZERO else [f"{remote}..{local}"]
        objs = {}
        for o in lines(git("rev-list", "--objects", *rng)):
            oid, _, path = o.partition(" ")
            if path and oid not in seen:
                objs[oid] = path
        seen.update(objs)
        for oid, size in blob_sizes(list(objs)).items():
            path = objs[oid]
            if size >= BLOCK:
                rep.block.append(f"{path} ({oid[:10]}) is {mib(size)} in the pushed commits (limit {mib(BLOCK)})")
            elif size > WARN:
                rep.warn.append(f"{path} ({oid[:10]}) is {mib(size)} in the pushed commits")
            if generated(path):
                rep.block.append(f"{path} ({oid[:10]}) looks like a generated or local-only file")
            if size <= SCAN_LIMIT:
                hits = scan_secret(git("cat-file", "blob", oid))
                if hits:
                    rep.block.append(f"{path} ({oid[:10]}): possible {', '.join(hits)}")
    return rep.finish(f"pre-push audit of {len(seen)} new objects")


def full(deep):
    rep = Report()
    top = git("rev-parse", "--show-toplevel").decode().strip()
    tracked = []
    for l in lines(git("ls-files", "-s", "-z").replace(b"\0", b"\n")):
        meta, path = l.split("\t", 1)
        tracked.append((path, meta.split()[1]))
    sizes = blob_sizes([o for _, o in tracked])
    entries = [(p, sizes.get(o, 0), o) for p, o in tracked]
    check_entries(rep, entries, lambda p, o: git("cat-file", "blob", o))
    untracked = [p for p in lines(git("ls-files", "-o", "--exclude-standard", "-z").replace(b"\0", b"\n"))]
    def read_file(p, _):
        with open(os.path.join(top, p), "rb") as f:
            return f.read(SCAN_LIMIT + 1)
    loose = [(p, os.path.getsize(os.path.join(top, p)), None) for p in untracked]
    check_entries(rep, loose, read_file)
    for p in lines(git("ls-files", "-ci", "--exclude-standard")):
        rep.warn.append(f"{p} is tracked but matches .gitignore; remediation needs `git rm --cached` by the owner")
    total = sum(s for _, s, _ in entries)
    print(f"Tracked: {len(entries)} files, {mib(total)} (budget {mib(TREE_BUDGET)})")
    if total > TREE_BUDGET:
        rep.warn.append(f"tracked tree is {mib(total)}, over the ~100 MiB budget")
    print(f"Untracked, not ignored: {len(loose)} files, {mib(sum(s for _, s, _ in loose))}")
    head = git("rev-parse", "--verify", "-q", "HEAD", check=False).strip()
    if head:
        commits = len(lines(git("rev-list", "HEAD")))
        objs = [o.split(" ", 1)[0] for o in lines(git("rev-list", "--objects", "--all"))]
        hist = sum(blob_sizes(objs).values())
        print(f"History (all refs): {commits} commits on HEAD, {mib(hist)} of unique blobs (uncompressed)")
    for l in lines(git("count-objects", "-v")):
        k, _, v = l.partition(": ")
        if k in ("size", "size-pack", "size-garbage"):
            print(f".git {k}: {mib(int(v) * 1024)}")
    if deep:
        un = [l.split()[2] for l in lines(git("fsck", "--unreachable", "--no-reflogs", check=False)) if l.startswith("unreachable blob")]
        print(f"Unreachable blobs: {len(un)}, {mib(sum(blob_sizes(un).values()))} (local only; reclaimable by the owner with gc/prune)")
    return rep.finish("repository audit")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--staged", action="store_true")
    g.add_argument("--push", action="store_true")
    g.add_argument("--deep", action="store_true")
    a = ap.parse_args()
    os.chdir(git("rev-parse", "--show-toplevel").decode().strip())
    sys.exit(staged() if a.staged else push() if a.push else full(a.deep))


if __name__ == "__main__":
    main()
