"""Regression tests for tools/repo_audit.py. Every test builds a throwaway repository in a temporary directory
(deleted afterwards); the Acuity repository, its index and its objects are never touched.

  python tools/test_repo_audit.py

Covers: a staged set whose paths exceed the Windows command-line limit (the WinError 206 failure), spaces, Unicode,
a newline in a file name (index-only entry), a submodule gitlink, an untracked path over 260 characters, and the
blocking rules (size limit, secret, generated file) in --staged, --push and full mode."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

AUDIT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "repo_audit.py")
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_NOSYSTEM": "1", "ACUITY_AUDIT_BLOCK_MIB": "1",
       "ACUITY_AUDIT_WARN_MIB": "0.5"}
FAKE_KEY = "ghp_" + "A" * 36  # matches the GitHub-token pattern; not a real token


class Repo:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="audit_test_")
        self.git("init", "-q")
        self.git("config", "core.hooksPath", os.devnull)  # fixture only: the audit is invoked directly below
        self.git("config", "core.longpaths", "true")

    def git(self, *args, data=None):
        r = subprocess.run(["git", "-C", self.dir, *args], input=data, capture_output=True, env=ENV)
        if r.returncode:
            raise RuntimeError(f"git {args[0]}: {r.stderr.decode(errors='replace')}")
        return r.stdout

    def blob(self, content):
        return self.git("hash-object", "-w", "--stdin", data=content).decode().strip()

    def stage(self, entries):
        """entries: [(mode, object id, path)] written to the fixture index via stdin (no path on a command line)."""
        data = b"".join(f"{m} {o}\t".encode() + p.encode("utf-8") + b"\0" for m, o, p in entries)
        self.git("update-index", "-z", "--add", "--index-info", data=data)

    def write(self, path, content):
        full = os.path.join(self.dir, path)
        if os.name == "nt":
            full = "\\\\?\\" + os.path.abspath(full)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(content)

    def audit(self, *args, stdin=b""):
        r = subprocess.run([sys.executable, AUDIT, *args], cwd=self.dir, input=stdin, capture_output=True, env=ENV)
        return r.returncode, r.stdout.decode("utf-8", errors="replace") + r.stderr.decode("utf-8", errors="replace")

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.r = Repo()

    def tearDown(self):
        self.r.close()

    def test_large_staged_set_and_odd_names(self):
        ok = self.r.blob(b"plain text\n")
        names = [f"dir with spaces/deeply/nested/folder_{i:05d}_{'x' * 60}.txt" for i in range(1500)]
        names += ["unicode/ünïcødé_文件_Δ.txt", "spaces in name.md"]
        if os.name != "nt":  # Git for Windows refuses a newline in an index path ("Ignoring path")
            names.append("line\nbreak.txt")
        self.assertGreater(sum(len(n) + 3 for n in names), 32767)  # would not fit on a Windows command line
        self.r.stage([("100644", ok, n) for n in names])
        code, out = self.r.audit("--staged")
        self.assertEqual(code, 0, out)
        self.assertIn(f"pre-commit audit of {len(names)} staged files", out)
        self.assertNotIn("Traceback", out)

    def test_staged_blocks(self):
        big = self.r.blob(b"0" * (1024 * 1024 + 10))       # over the (test) block limit
        warn = self.r.blob(b"1" * (600 * 1024))             # over the (test) warn limit
        secret = self.r.blob(f"token = '{FAKE_KEY}'\n".encode())
        exe = self.r.blob(b"MZ")
        sub = "1" * 40                                       # gitlink: a commit id, never read as a blob
        self.r.stage([("100644", big, "data/big file.bin"), ("100644", warn, "data/wärn.bin"),
                      ("100644", secret, "conf/sëttings.py"), ("100644", exe, "bin/tool.exe"), ("160000", sub, "ext/sub")])
        code, out = self.r.audit("--staged")
        self.assertEqual(code, 1, out)
        self.assertIn("BLOCK data/big file.bin is", out)
        self.assertIn("WARN  data/wärn.bin is", out)
        self.assertIn("conf/sëttings.py: possible GitHub token", out)
        self.assertIn("bin/tool.exe looks like a generated", out)
        self.assertNotIn("ext/sub", out)
        self.assertNotIn("Traceback", out)

    def test_push(self):
        secret = self.r.blob(f"key: '{FAKE_KEY}'\n".encode())
        ok = self.r.blob(b"fine\n")
        self.r.stage([("100644", ok, f"many/{i:04d} ü.txt") for i in range(300)] + [("100644", secret, "leak.txt")])
        tree = self.r.git("write-tree").decode().strip()
        commit = self.r.git("commit-tree", tree, "-m", "fixture", data=b"").decode().strip()
        code, out = self.r.audit("--push", stdin=f"refs/heads/main {commit} refs/heads/main {'0' * 40}\n".encode())
        self.assertEqual(code, 1, out)
        self.assertIn("leak.txt (", out)
        self.assertIn("possible GitHub token", out)
        self.assertNotIn("Traceback", out)

    def test_full_with_long_untracked_path(self):
        self.r.stage([("100644", self.r.blob(b"tracked\n"), "tracked ü.txt")])
        long_path = "/".join(["segment_" + "y" * 40] * 6) + "/untracked file ünï.txt"
        self.assertGreater(len(os.path.join(self.r.dir, long_path)), 260)
        self.r.write(long_path, f"password = '{'z' * 12}'\n".encode())
        code, out = self.r.audit()
        self.assertEqual(code, 1, out)                        # the untracked credential is found and blocks
        self.assertIn("untracked file ünï.txt: possible credential assignment", out)
        self.assertIn("Untracked, not ignored: 1 files", out)
        self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
