#!/usr/bin/env python3
"""Planted self-test for labkit/erdos_map/build.py.

Builds a toy formal-conjectures tree, a toy formal-conjectures-proofs git repo (main + one open PR head),
a toy tracker README and a toy rh-lab tree, with ONE statement planted per status. The check compares the
SET of (key, status) pairs with the planted set, so a classifier that loses or mislabels any row fails.
Then each control is broken on purpose and the test confirms the break is seen (the check can go red).

Run: python3 -I labkit/erdos_map/test_build.py      (exit 0 = PASS)
"""
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build  # noqa: E402

FC = {
    "1": '''namespace Erdos1
@[category research solved, AMS 5]
theorem erdos_1 : True := by sorry
@[category research solved, AMS 5]
theorem erdos_1.variants.up : True := by sorry
@[category API]
theorem helper : True := by sorry
end Erdos1
''',
    "2": '''namespace Erdos2
@[category research solved, AMS 5,
  formal_proof using lean4 at
    "https://example.org/theirs"]
theorem erdos_2 : True := by sorry
@[category research solved, AMS 5]
theorem erdos_2.variants.pr : True := by sorry
end Erdos2
''',
    "3": '''namespace Erdos3
@[category research open, AMS 5]
theorem erdos_3 : True := by sorry
@[category research solved, AMS 5]
theorem erdos_3.variants.part : True := by sorry
@[category research solved, AMS 5]
theorem erdos_3.variants.priv : True := by sorry
end Erdos3
''',
    "4": '''namespace Erdos4
@[category research solved, AMS 5]
theorem erdos_kleitman : True := by sorry
@[category research solved, AMS 5]
theorem erdos_4.variants.solved_untouched : True := by sorry
end Erdos4
''',
}
TRACKER = """| Merged | PR | What landed |
|---|---|---|
| 2026-12-09 | [#10](https://github.com/google-deepmind/formal-conjectures/pull/10) | CramerConjecture, ErdosProblems/1: [`erdos_1`](https://palomar-registry.org/entry.html?id=X), [`cramer_conjecture.variants.conditional_rh`](https://palomar-registry.org/entry.html?id=X) |
- [#11](https://github.com/google-deepmind/formal-conjectures/pull/11) feat(ErdosProblems/4): link proofs of `erdos_kleitman`
"""
FCP_MAIN = '''namespace Erdos1
theorem erdos_1.variants.up : True := trivial
end Erdos1
namespace Erdos3
def Hyp : Prop := True
theorem erdos_3.variants.part_of_hyp (h : Hyp) : True := trivial
end Erdos3
'''
FCP_PR = '''namespace Erdos2
theorem erdos_2.variants.pr : True := trivial
end Erdos2
'''
RHLAB = '''namespace Erdos3
theorem erdos_3.variants.priv : True := trivial
end Erdos3
'''
PLANTED = {
    "1:erdos_1": "MERGED",
    "1:erdos_1.variants.up": "PROVED",
    "2:erdos_2": "OTHERS",
    "2:erdos_2.variants.pr": "PROVED_PR",
    "3:erdos_3": "OPEN",
    "3:erdos_3.variants.part": "PARTIAL",
    "3:erdos_3.variants.priv": "PRIVATE",
    "4:erdos_kleitman": "UPSTREAM_OPEN",
    "4:erdos_4.variants.solved_untouched": "SOLVED",
}
PLANTED_PUBLIC = dict(PLANTED, **{"3:erdos_3.variants.priv": "SOLVED"})


def sh(cwd, *a):
    subprocess.run(a, cwd=cwd, check=True, capture_output=True)


def fixture(root):
    fc = os.path.join(root, "fc"); d = os.path.join(fc, "FormalConjectures", "ErdosProblems")
    os.makedirs(d)
    for n, t in FC.items():
        open(os.path.join(d, f"{n}.lean"), "w").write(t)
    open(os.path.join(d, "README.md"), "w").write("not a problem\n")
    tr = os.path.join(root, "README.md"); open(tr, "w").write(TRACKER)
    fcp = os.path.join(root, "fcp"); os.makedirs(fcp)
    sh(fcp, "git", "init", "-q", "-b", "main")
    sh(fcp, "git", "config", "user.email", "t@t"); sh(fcp, "git", "config", "user.name", "t")
    open(os.path.join(fcp, "Main.lean"), "w").write(FCP_MAIN)
    sh(fcp, "git", "add", "."); sh(fcp, "git", "commit", "-qm", "main")
    sh(fcp, "git", "update-ref", "refs/remotes/origin/main", "HEAD")
    sh(fcp, "git", "checkout", "-qb", "pr")
    open(os.path.join(fcp, "Pr.lean"), "w").write(FCP_PR)
    sh(fcp, "git", "add", "."); sh(fcp, "git", "commit", "-qm", "pr")
    sh(fcp, "git", "update-ref", "refs/remotes/pr/7", "HEAD")
    prs = os.path.join(root, "prs.tsv")
    open(prs, "w").write("7\topen\ttrue\tfalse\tpr\tPR seven\n3\tclosed\ttrue\tfalse\told\told\n")
    rh = os.path.join(root, "rh"); os.makedirs(os.path.join(rh, "problems", "x"))
    open(os.path.join(rh, "problems", "x", "P.lean"), "w").write(RHLAB)
    return fc, tr, fcp, prs, rh


def run(fc, tr, fcp, prs, rh, out, public=False):
    args = ["--fc", fc, "--fc-commit", "abc", "--tracker", tr, "--fcp", fcp, "--fcp-prs", prs,
            "--out", out] + (["--public"] if public else ["--rhlab", rh])
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()):
        build.main(args)
    return json.load(open(os.path.join(out, "erdos_map.json")))


def pairs(data):
    return {s["key"]: s["status"] for s in data["statements"]}


def main():
    fails = []
    with tempfile.TemporaryDirectory() as root:
        fc, tr, fcp, prs, rh = fixture(root)
        priv = run(fc, tr, fcp, prs, rh, os.path.join(root, "o1"))
        got = pairs(priv)
        if set(got.items()) != set(PLANTED.items()):
            fails.append(f"private: missing {set(PLANTED.items()) - set(got.items())}, "
                         f"extra {set(got.items()) - set(PLANTED.items())}")
        if priv["tracker_unmatched"]:
            fails.append(f"tracker_unmatched {priv['tracker_unmatched']}")
        tiles = {p["problem"]: p["status"] for p in priv["problems"]}
        if tiles != {1: "MERGED", 2: "PROVED_PR", 3: "PARTIAL", 4: "UPSTREAM_OPEN"}:
            fails.append(f"tiles {tiles}")
        pub = run(fc, tr, fcp, prs, rh, os.path.join(root, "o2"), public=True)
        if set(pairs(pub).items()) != set(PLANTED_PUBLIC.items()):
            fails.append(f"public: {pairs(pub)}")
        blob = json.dumps(pub)
        if '"path"' in blob or "PRIVATE\"" in blob.replace('"PRIVATE": 0', ""):
            fails.append("public output mentions a private path or PRIVATE row")

        # ---- the check must be able to go red: each break must be seen
        breaks = 0
        # B1: drop the PR head ref -> build refuses (an open PR that was not read is not "absent")
        sh(fcp, "git", "update-ref", "-d", "refs/remotes/pr/7")
        try:
            run(fc, tr, fcp, prs, rh, os.path.join(root, "o3"))
            fails.append("B1: missing PR head was not refused")
        except SystemExit:
            breaks += 1
        sh(fcp, "git", "update-ref", "refs/remotes/pr/7", "pr")
        # B2: tracker names a statement FC lacks -> reported as unmatched, not silently dropped
        open(tr, "a").write("- [#12](https://x/pull/12) feat(ErdosProblems/4): link `no_such_thing`\n")
        if "4:no_such_thing" in run(fc, tr, fcp, prs, rh, os.path.join(root, "o4"))["tracker_unmatched"]:
            breaks += 1
        else:
            fails.append("B2: unknown tracker name not reported")
        open(tr, "w").write(TRACKER)
        # B3: a mislabelled planted row makes the set comparison fail
        bad = dict(PLANTED, **{"1:erdos_1.variants.up": "SOLVED"})
        if set(bad.items()) != set(pairs(priv).items()):
            breaks += 1
        else:
            fails.append("B3: set comparison cannot see a mislabel")
        # B4: --public with --rhlab is refused
        try:
            build.main(["--fc", fc, "--fc-commit", "a", "--tracker", tr, "--fcp", fcp, "--fcp-prs", prs,
                        "--out", os.path.join(root, "o5"), "--public", "--rhlab", rh])
            fails.append("B4: --public --rhlab not refused")
        except SystemExit:
            breaks += 1
    print(f"planted statements {len(PLANTED)}, breaks seen {breaks}/4")
    if fails:
        print("FAIL"); [print(" -", f) for f in fails]; sys.exit(1)
    print("PASS")


if __name__ == "__main__":
    main()
