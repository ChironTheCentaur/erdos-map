#!/usr/bin/env python3
"""Erdős map generator: one row per formal-conjectures (FC) Erdős statement, with our status.

Stdlib only. Every row is derived from machine-written sources; nothing is typed in:

  --fc DIR        checkout of google-deepmind/formal-conjectures (needs FormalConjectures/ErdosProblems/)
  --fc-commit SHA the commit of that checkout (used in links, so links are pinned)
  --tracker FILE  README.md of ChironTheCentaur/ChironTheCentaur (the upstream PR tracker block,
                  written daily by scripts/update_tracker.py)
  --fcp DIR       git clone of ChironTheCentaur/formal-conjectures-proofs; open PR heads fetched as
                  refs/remotes/pr/<n> (see README.md here)
  --fcp-prs TSV   number<TAB>state<TAB>draft<TAB>merged<TAB>branch<TAB>title, from the GitHub API
  --rhlab DIR     OPTIONAL rh-lab checkout (private). Rows found only here get status PRIVATE.
  --public        drop every PRIVATE row and every rh-lab path (what a public build must use)

Statuses (best first; a problem's tile takes the best status among its statements):
  MERGED        our PR adding a formal_proof link was merged upstream
  UPSTREAM_OPEN our upstream PR naming the statement is open
  PROVED        proved verbatim in formal-conjectures-proofs main (public), not yet upstream
  PROVED_PR     proved verbatim in an open formal-conjectures-proofs PR (public)
  PARTIAL       public, from a named hypothesis (theorem `<stmt>_of_<Prop>`)
  PRIVATE       proved or partial in rh-lab only (never emitted with --public)
  OTHERS        FC already links someone else's formal proof, and none of ours
  SOLVED        FC marks it solved, no formal proof linked, nothing of ours
  OPEN          FC marks it open, nothing of ours
  OTHER_CAT     any other FC category (test, textbook, undergraduate, ...)
"""
import argparse, json, os, re, subprocess, sys

STATUSES = ["MERGED", "UPSTREAM_OPEN", "PROVED", "PROVED_PR", "PARTIAL", "PRIVATE",
            "OTHERS", "SOLVED", "OPEN", "OTHER_CAT"]
RANK = {s: i for i, s in enumerate(STATUSES)}
OURS = {"MERGED", "UPSTREAM_OPEN", "PROVED", "PROVED_PR", "PARTIAL", "PRIVATE"}
FCP_URL = "https://github.com/ChironTheCentaur/formal-conjectures-proofs"
FC_URL = "https://github.com/google-deepmind/formal-conjectures"

DECL_RE = re.compile(r"^\s*(?:@\[[^\]]*\]\s*)?(?:protected\s+|private\s+)?(theorem|lemma)\s+([^\s:({\[]+)")
NS_RE = re.compile(r"^\s*namespace\s+(\S+)")
END_RE = re.compile(r"^\s*end\s+(\S+)")
CAT_RE = re.compile(r"category\s+([A-Za-z ]+?)\s*(?:,|\])")
LINK_RE = re.compile(r'formal_proof\s+using\s+\w+\s+at\s+"([^"]+)"', re.S)
AREA_RE = re.compile(r"ErdosProblems/(\d+)")
TICK_RE = re.compile(r"`([^`]+)`")


def canon(qualified):
    """Erdos739.erdos_739.variants.x -> (739, 'erdos_739.variants.x'); Erdos1023.erdos_kleitman ->
    (1023, 'erdos_kleitman'). Leading Capitalised namespace segments are dropped; the problem number
    comes from an `ErdosN` segment, else from an `erdos_N` prefix, else None."""
    segs = qualified.split(".")
    n = None
    i = 0
    while i < len(segs) - 1 and segs[i][:1].isupper():
        m = re.fullmatch(r"Erdos(\d+)", segs[i])
        if m:
            n = int(m.group(1))
        i += 1
    short = ".".join(segs[i:])
    if n is None:
        m = re.match(r"erdos_(\d+)\b", short)
        n = int(m.group(1)) if m else None
    return n, short


def key(n, short):
    return f"{n}:{short}"


def resolve(fc, n, name):
    """Tracker names: full short form, or a title's tail (`hunter`) -> the unique FC key, else None."""
    k = key(n, name)
    if k in fc:
        return k
    tails = [x for x in fc if fc[x]["problem"] == n and (x.endswith("." + name) or x.endswith(":" + name))]
    return tails[0] if len(tails) == 1 else None


# ---------------------------------------------------------------- FC (the universe)
def fc_statements(fc_dir):
    """{decl: {problem, category, link}} for every theorem in FormalConjectures/ErdosProblems/N.lean."""
    root = os.path.join(fc_dir, "FormalConjectures", "ErdosProblems")
    out = {}
    for fn in sorted(os.listdir(root)):
        m = re.fullmatch(r"(\d+)\.lean", fn)
        if not m:
            continue
        n = int(m.group(1))
        text = open(os.path.join(root, fn), encoding="utf-8").read()
        # walk attribute blocks: an @[...] block (may span lines) directly before `theorem NAME`
        for am in re.finditer(r"@\[([^\]]*)\]\s*\n\s*(?:protected\s+)?theorem\s+([^\s:({\[]+)", text):
            attrs = am.group(1)
            _, short = canon(am.group(2))
            cat = CAT_RE.search(attrs + "]")
            if not cat or not cat.group(1).strip().startswith("research"):
                continue                       # API lemmas, tests, textbook facts: not map statements
            link = LINK_RE.search(attrs)
            out[key(n, short)] = {"problem": n, "short": short, "category": cat.group(1).strip() if cat else "",
                         "link": link.group(1) if link else None}
    return out


# ---------------------------------------------------------------- tracker (our upstream PRs)
def tracker_rows(readme_text, fc):
    """(merged, open, unmatched): {fc key: pr_url} parsed from the profile README tracker block.
    Only lines naming ErdosProblems/N are read; every backticked Erdős name must resolve to an FC
    key. Multi-area rows that also name a non-Erdős area (e.g. `CramerConjecture, ErdosProblems/233:`)
    skip non-Erdős declaration names cleanly."""
    merged, opened, unmatched = {}, {}, []
    for line in readme_text.splitlines():
        if line.startswith("| 20") and "ErdosProblems/" in line:
            cells = [c.strip() for c in line.strip("|").split("|")]
            target, names = merged, TICK_RE.findall(cells[2])
            prefix = cells[2].split(":", 1)[0]
            areas = [int(m) for m in AREA_RE.findall(prefix)]
            has_other_area = any(
                a.strip() and not AREA_RE.fullmatch(a.strip()) for a in prefix.split(",")
            )
        elif line.startswith("- [#") and "ErdosProblems/" in line:
            target, names = opened, TICK_RE.findall(line)
            areas = [int(m) for m in AREA_RE.findall(line)]
            has_other_area = False
        else:
            continue
        pr = re.search(r"\((https://[^)]+/pull/\d+)\)", line)
        for d in names:
            dn, short = canon(d)
            k = next((resolve(fc, a, short) for a in areas if resolve(fc, a, short) is not None), None)
            if k is None:
                if has_other_area and dn is None and not short.startswith("erdos_"):
                    continue
                unmatched.append(f"{areas[0]}:{d}")
            else:
                target[k] = pr.group(1) if pr else None
    return merged, opened, unmatched


# ---------------------------------------------------------------- Lean sources of ours
def lean_decls(text):
    """Fully-qualified-then-stripped theorem/lemma names in a Lean file, plus `def X ... : Prop` names."""
    names, props, stack = [], set(), []
    for line in text.splitlines():
        m = NS_RE.match(line)
        if m:
            stack.append(m.group(1)); continue
        m = END_RE.match(line)
        if m and stack and stack[-1] == m.group(1):
            stack.pop(); continue
        m = DECL_RE.match(line)
        if m:
            names.append(canon(".".join(stack + [m.group(2)])))
        pm = re.match(r"^\s*def\s+(\w+)\b.*:\s*Prop\s*:=", line)
        if pm:
            props.add(pm.group(1))
    return names, props


def credit_lines(text):
    keep = []
    for line in text.splitlines()[:120]:
        if re.search(r"credit|ported|adapted from|origin:|own route|clean-room", line, re.I):
            keep.append(line.strip(" *-/!#`"))
    return " ".join(keep)[:300]


def classify_file(text, fc):
    """[(decl, kind, hypothesis)] for FC Erdős statements this Lean file proves.
    kind = 'proved' when a theorem carries the FC name exactly, 'partial' for `<FC name>_of_<X>`."""
    names, props = lean_decls(text)
    hits = []
    for n, nm in names:
        if n is None:
            continue
        if key(n, nm) in fc:
            hits.append((key(n, nm), "proved", None))
            continue
        m = re.match(r"(.+?)_of_(\w+)$", nm)
        if m and key(n, m.group(1)) in fc:
            hits.append((key(n, m.group(1)), "partial", m.group(2)))
    return hits


def git(dir_, *args):
    return subprocess.run(["git", "-C", dir_, *args], capture_output=True, text=True, check=True).stdout


def fcp_sources(fcp_dir, fc, prs):
    """Rows from formal-conjectures-proofs main and open PR heads."""
    rows = []
    main_sha = git(fcp_dir, "rev-parse", "origin/main").strip()
    files = [f for f in git(fcp_dir, "ls-tree", "-r", "--name-only", main_sha).splitlines()
             if f.endswith(".lean")]
    for f in files:
        text = git(fcp_dir, "show", f"{main_sha}:{f}")
        if "erdos_" not in text:
            continue
        for decl, kind, hyp in classify_file(text, fc):
            rows.append({"decl": decl, "source": "fcp-main", "kind": kind, "hypothesis": hyp,
                         "url": f"{FCP_URL}/blob/{main_sha}/{f}", "credit": credit_lines(text)})
    for pr in prs:
        if pr["state"] != "open":
            continue
        ref = f"refs/remotes/pr/{pr['number']}"
        try:
            head = git(fcp_dir, "rev-parse", ref).strip()
        except subprocess.CalledProcessError:
            raise SystemExit(f"open PR #{pr['number']} has no fetched head {ref}: fetch it (README)")
        changed = git(fcp_dir, "diff", "--name-only", f"{main_sha}...{head}").splitlines()
        for f in changed:
            if not f.endswith(".lean"):
                continue
            try:
                text = git(fcp_dir, "show", f"{head}:{f}")
            except subprocess.CalledProcessError:
                continue                                    # deleted in the PR
            for decl, kind, hyp in classify_file(text, fc):
                rows.append({"decl": decl, "source": f"fcp-pr-{pr['number']}", "kind": kind,
                             "hypothesis": hyp, "url": f"{FCP_URL}/pull/{pr['number']}",
                             "credit": credit_lines(text)})
    return rows, main_sha


def rhlab_sources(rh_dir, fc):
    rows = []
    for dp, _, fns in os.walk(os.path.join(rh_dir, "problems")):
        for fn in fns:
            if not fn.endswith(".lean"):
                continue
            p = os.path.join(dp, fn)
            text = open(p, encoding="utf-8", errors="replace").read()
            if "erdos_" not in text:
                continue
            for decl, kind, hyp in classify_file(text, fc):
                rows.append({"decl": decl, "source": "rh-lab", "kind": kind, "hypothesis": hyp,
                             "url": None, "path": os.path.relpath(p, rh_dir),
                             "rests_on_grh": "RESTS_ON_GRH" in text, "credit": credit_lines(text)})
    return rows


# ---------------------------------------------------------------- assembly
def statement_status(fcrow, decl, merged, opened, ours):
    if decl in merged:
        return "MERGED"
    if decl in opened:
        return "UPSTREAM_OPEN"
    kinds = {(r["source"].split("-")[0] + "-" + r["source"].split("-")[1], r["kind"]) for r in ours}
    if ("fcp-main", "proved") in kinds:
        return "PROVED"
    if ("fcp-pr", "proved") in kinds:
        return "PROVED_PR"
    if any(k[1] == "partial" and k[0].startswith("fcp") for k in kinds):
        return "PARTIAL"
    if ours:
        return "PRIVATE"
    if fcrow["link"]:
        return "OTHERS"
    cat = fcrow["category"]
    if cat == "research solved":
        return "SOLVED"
    if cat == "research open":
        return "OPEN"
    return "OTHER_CAT"


def build(fc, merged, opened, our_rows, fc_commit, public):
    by_decl = {}
    for r in our_rows:
        if public and r["source"] == "rh-lab":
            continue
        by_decl.setdefault(r["decl"], []).append(r)
    stmts = []
    for decl, fr in sorted(fc.items(), key=lambda kv: (kv[1]["problem"], kv[0])):
        ours = by_decl.get(decl, [])
        st = statement_status(fr, decl, merged, opened, ours)
        if public and st == "PRIVATE":
            raise AssertionError("PRIVATE row survived --public")   # unreachable by construction
        stmts.append({"key": decl, "decl": fr["short"], "problem": fr["problem"], "fc_category": fr["category"],
                      "fc_link": fr["link"], "status": st,
                      "upstream_pr": merged.get(decl) or opened.get(decl),
                      "ours": [{k: v for k, v in r.items() if not (public and k == "path")}
                               for r in ours]})
    problems = {}
    for s in stmts:
        p = problems.setdefault(s["problem"], {"problem": s["problem"], "status": "OTHER_CAT",
                                               "statements": []})
        p["statements"].append(s["key"])
        if RANK[s["status"]] < RANK[p["status"]]:
            p["status"] = s["status"]
    for p in problems.values():
        n = p["problem"]
        p["erdosproblems"] = f"https://www.erdosproblems.com/{n}"
        p["fc_file"] = f"{FC_URL}/blob/{fc_commit}/FormalConjectures/ErdosProblems/{n}.lean"
    counts = {s: sum(1 for p in problems.values() if p["status"] == s) for s in STATUSES}
    scounts = {s: sum(1 for x in stmts if x["status"] == s) for s in STATUSES}
    return {"fc_commit": fc_commit, "public": public, "counts_by_problem": counts,
            "counts_by_statement": scounts, "problems": [problems[k] for k in sorted(problems)],
            "statements": stmts}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fc", required=True); ap.add_argument("--fc-commit", required=True)
    ap.add_argument("--tracker", required=True)
    ap.add_argument("--fcp", required=True); ap.add_argument("--fcp-prs", required=True)
    ap.add_argument("--rhlab"); ap.add_argument("--public", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.public and a.rhlab:
        raise SystemExit("--public and --rhlab together: a public build never reads rh-lab")
    fc = fc_statements(a.fc)
    merged, opened, unknown = tracker_rows(open(a.tracker, encoding="utf-8").read(), fc)
    prs = []
    for line in open(a.fcp_prs, encoding="utf-8"):
        c = line.rstrip("\n").split("\t")
        prs.append({"number": int(c[0]), "state": c[1], "title": c[5]})
    rows, fcp_sha = fcp_sources(a.fcp, fc, prs)
    if a.rhlab:
        rows += rhlab_sources(a.rhlab, fc)
    data = build(fc, merged, opened, rows, a.fc_commit, a.public)
    data["fcp_commit"] = fcp_sha
    data["tracker_unmatched"] = unknown
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "erdos_map.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    tpl = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "site", "index.html"),
               encoding="utf-8").read()
    slim = dict(data, statements=[dict(st, ours=[{k: o[k] for k in ("source", "kind", "hypothesis", "url")}
                                                 for o in st["ours"]]) for st in data["statements"]])
    blob = json.dumps(slim, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    assert tpl.count("/*ERDOS_MAP_DATA*/") == 1
    with open(os.path.join(a.out, "index.html"), "w", encoding="utf-8") as f:
        f.write(tpl.replace("/*ERDOS_MAP_DATA*/", blob))
    print(json.dumps({"problems": len(data["problems"]), "statements": len(data["statements"]),
                      "by_problem": data["counts_by_problem"],
                      "by_statement": data["counts_by_statement"],
                      "tracker_unmatched": len(unknown)}, indent=1))


if __name__ == "__main__":
    main()
