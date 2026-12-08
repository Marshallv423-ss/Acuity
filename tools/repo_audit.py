"""Acuity repository audit: file sizes, generated artifacts, secrets, ignore-rule drift and repository size.

Usage (from anywhere inside the repository):
  python tools/repo_audit.py            full report on tracked and untracked (non-ignored) files
  python tools/repo_audit.py --staged   pre-commit check of the staged snapshot
  python tools/repo_audit.py --push     pre-push check; reads the hook's ref lines from stdin
  python tools/repo_audit.py --deep     full report plus unreachable-object accounting (slow on large .git)

Exit status 1 means a blocking problem: a file of 100 MiB or more, a likely secret, or a generated
artifact about to be committed or pushed. Files over 10 MiB only warn. The script never modifies the
repository; it only runs read-only git commands.

File lists never go on a git command line (Windows limits it to 32,767 characters: a large commit failed
with WinError 206). The index and object lists are read whole and filtered here, object ids go to git on
stdin, paths are NUL-separated (-z) and decoded as UTF-8 with surrogateescape, so spaces, newlines,
Unicode and long paths are handled.
"""
import argparse
import fnmatch
import os
import re
import subprocess
import sys
import threading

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
    """Run git with a fixed, short argument list (never a list of paths); data goes to stdin."""
    try:
        r = subprocess.run(["git", *args], input=data, capture_output=True, check=False)
    except OSError as e:  # git missing from PATH, or the OS refused the command line
        sys.exit(f"repo_audit: cannot run git {' '.join(args[:2])}: {e}")
    if check and r.returncode:
        sys.exit(f"repo_audit: git {' '.join(args[:4])} failed: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def lines(out):
    return [l for l in out.decode("utf-8", errors="replace").split("\n") if l]


def zpaths(out):
    """NUL-separated git output (-z) -> str; surrogateescape keeps any byte sequence round-trippable."""
    return [p.decode("utf-8", errors="surrogateescape") for p in out.split(b"\0") if p]


def index_entries():
    """{path: object id} for every stage-0 (or, if conflicted, first) entry of the index, from one ls-files."""
    idx = {}
    for rec in zpaths(git("ls-files", "-s", "-z")):
        meta, _, path = rec.partition("\t")
        parts = meta.split()
        if len(parts) == 3 and (path not in idx or parts[2] == "0"):
            idx[path] = parts[1]
    return idx


def show(path):
    """Printable form of a path (undecodable bytes shown escaped)."""
    return path.encode("utf-8", errors="surrogateescape").decode("utf-8", errors="backslashreplace")


def read_blobs(objects):
    """{object id: content} for the blob objects among `objects`, via one `git cat-file --batch` (ids on stdin)."""
    objects = list(dict.fromkeys(objects))
    if not objects:
        return {}
    try:
        p = subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL)
    except OSError as e:
        sys.exit(f"repo_audit: cannot run git cat-file: {e}")

    def feed():  # writer thread: stdout is read concurrently, so neither pipe can fill and deadlock
        try:
            p.stdin.write("".join(o + "\n" for o in objects).encode())
        finally:
            p.stdin.close()
    t = threading.Thread(target=feed, daemon=True)
    t.start()
    out = {}
    for _ in objects:
        head = p.stdout.readline().split()
        if len(head) == 3:  # "<id> <type> <size>", then <size> bytes and a newline
            size = int(head[2])
            data = p.stdout.read(size)
            p.stdout.read(1)
            if head[1] == b"blob":
                out[head[0].decode()] = data
        elif not head:  # git stopped early
            break
    t.join()
    p.stdout.close()
    p.wait()
    return out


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
        name = show(path)
        if size >= BLOCK:
            rep.block.append(f"{name} is {mib(size)} (limit {mib(BLOCK)})")
        elif size > WARN:
            rep.warn.append(f"{name} is {mib(size)} (over {mib(WARN)})")
        if generated(path):
            rep.block.append(f"{name} looks like a generated or local-only file")
        if size <= SCAN_LIMIT:
            hits = scan_secret(read(path, obj))
            if hits:
                rep.block.append(f"{name}: possible {', '.join(hits)}")


def check_blobs(rep, entries):
    """check_entries for index / history objects; the scanned contents come from one cat-file batch."""
    contents = read_blobs([o for _, s, o in entries if o and s <= SCAN_LIMIT])
    check_entries(rep, entries, lambda p, o: contents.get(o, b""))


def ignored_but_tracked(rep, note):
    for p in zpaths(git("ls-files", "-ci", "--exclude-standard", "-z")):
        rep.warn.append(f"{show(p)} is tracked but matches .gitignore{note}")


def staged():
    rep = Report()
    entries = []
    paths = zpaths(git("diff", "--cached", "--name-only", "--no-renames", "-z", "--diff-filter=ACMRT"))
    if paths:
        idx = index_entries()  # the whole index in one call, filtered here (no path list on the command line)
        sizes = blob_sizes(list(set(idx[p] for p in paths if p in idx)))
        # gitlinks (submodule commits) and other non-blobs have no size entry: size 0, nothing to scan
        entries = [(p, sizes.get(idx[p], 0), idx[p] if idx[p] in sizes else None) for p in paths if p in idx]
    check_blobs(rep, entries)
    ignored_but_tracked(rep, " (not untracked automatically)")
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
        sizes = blob_sizes(list(objs))
        contents = read_blobs([o for o, s in sizes.items() if s <= SCAN_LIMIT])
        for oid, size in sizes.items():
            path = show(objs[oid])
            if size >= BLOCK:
                rep.block.append(f"{path} ({oid[:10]}) is {mib(size)} in the pushed commits (limit {mib(BLOCK)})")
            elif size > WARN:
                rep.warn.append(f"{path} ({oid[:10]}) is {mib(size)} in the pushed commits")
            if generated(objs[oid]):
                rep.block.append(f"{path} ({oid[:10]}) looks like a generated or local-only file")
            if size <= SCAN_LIMIT:
                hits = scan_secret(contents.get(oid, b""))
                if hits:
                    rep.block.append(f"{path} ({oid[:10]}): possible {', '.join(hits)}")
    return rep.finish(f"pre-push audit of {len(seen)} new objects")


def full(deep):
    rep = Report()
    top = git("rev-parse", "--show-toplevel").decode().strip()
    tracked = list(index_entries().items())
    sizes = blob_sizes(list(set(o for _, o in tracked)))
    entries = [(p, sizes.get(o, 0), o if o in sizes else None) for p, o in tracked]
    check_blobs(rep, entries)
    untracked = zpaths(git("ls-files", "-o", "--exclude-standard", "-z"))

    def fs(p):  # Windows paths over MAX_PATH need the extended-length prefix unless long paths are enabled
        full = os.path.abspath(os.path.join(top, p))
        return "\\\\?\\" + full.replace("/", "\\") if os.name == "nt" and len(full) >= 240 and not full.startswith("\\\\") else full

    def read_file(p, _):
        try:
            with open(fs(p), "rb") as f:
                return f.read(SCAN_LIMIT + 1)
        except OSError:
            return b""
    loose = []
    for p in untracked:
        try:
            loose.append((p, os.path.getsize(fs(p)), None))
        except OSError as e:  # removed or unreadable since the listing
            rep.warn.append(f"{show(p)} could not be read ({e.__class__.__name__}); not scanned")
    check_entries(rep, loose, read_file)
    ignored_but_tracked(rep, "; remediation needs `git rm --cached` by the owner")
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
    for stream in (sys.stdout, sys.stderr):  # hook output goes to a pipe (cp1252 by default on Windows): write
        if hasattr(stream, "reconfigure"):    # UTF-8 like git itself, and never crash on an unencodable path
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    os.chdir(git("rev-parse", "--show-toplevel").decode("utf-8", errors="surrogateescape").strip())
    sys.exit(staged() if a.staged else push() if a.push else full(a.deep))


if __name__ == "__main__":
    main()
