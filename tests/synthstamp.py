"""Print which music code a diagnostic ran against (board #139522 markedet: 41 notes changed between synths and the
tables changed with them, so every gate table now names its synth). sha256 prefix of each file that shapes the notes,
the last commit that touched synth.py, and whether the working copy differs from it."""
import hashlib, subprocess, os
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ("synth.py", "tests/masking.py", "tests/masking_gate.py")

def stamp():
    h = " ".join("%s:%s" % (f, hashlib.sha256(open(os.path.join(R, f), "rb").read()).hexdigest()[:12])
                 for f in FILES if os.path.exists(os.path.join(R, f)))
    git = lambda *a: subprocess.run(["git", "-C", R] + list(a), capture_output=True, text=True).stdout.strip()
    c = git("log", "-1", "--format=%h", "--", "synth.py") or "?"
    dirty = " DIRTY" if git("status", "--porcelain", "--", *FILES) else ""
    return "synth version: %s (synth.py last commit %s%s)" % (h, c, dirty)

if __name__ == "__main__":
    print(stamp())
