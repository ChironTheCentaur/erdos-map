# Erdős problems map

One tile for each Erdős problem in [formal-conjectures](https://github.com/google-deepmind/formal-conjectures),
coloured by how far a Lean proof of one of its statements has got. Click a tile to see each research statement,
its status, and links to erdosproblems.com, the formal-conjectures file, the upstream pull request and the proof.

The page is rebuilt every day by `.github/workflows/pages.yml` from public sources only:

| Source | What it gives |
|---|---|
| `google-deepmind/formal-conjectures`, `FormalConjectures/ErdosProblems/*.lean` | every research statement, its category (open / solved) and any `formal_proof` link |
| tracker block of [ChironTheCentaur/ChironTheCentaur](https://github.com/ChironTheCentaur/ChironTheCentaur) | our merged and open upstream pull requests and the statements they name |
| [ChironTheCentaur/formal-conjectures-proofs](https://github.com/ChironTheCentaur/formal-conjectures-proofs), `main` and open pull requests | theorems carrying a statement's exact name (proved) or `name_of_Hypothesis` (partial) |

## Statuses

A problem's tile takes the best status among its statements, in this order:

1. **Proof merged upstream**: our pull request adding a `formal_proof` link was merged.
2. **Proposed upstream**: our upstream pull request naming the statement is open.
3. **Proved, public repo**: a theorem with the statement's exact name is in formal-conjectures-proofs `main`.
4. **Proved, open PR**: the same, in an open formal-conjectures-proofs pull request.
5. **Partial**: proved from a named hypothesis (theorem `name_of_Hypothesis`).
6. **Proved by others**: formal-conjectures links someone else's proof and none of ours.
7. **Solved, no formal proof** and **Open**: formal-conjectures' own category, nothing of ours.

Statements are linked, never copied. "Proved" here means a theorem carries the statement's exact name; each proof
module's statement fidelity (verbatim upstream statement, standard axioms only) is checked when it is written, not by
this page.

## Run locally

```
python3 -I test_build.py                 # planted self-test
GH_TOKEN=... scripts/fetch_sources.sh /tmp/src
python3 -I build.py --fc /tmp/src/fc --fc-commit $(git -C /tmp/src/fc rev-parse HEAD) \
  --tracker /tmp/src/tracker.md --fcp /tmp/src/fcp --fcp-prs /tmp/src/prs.tsv --public --out _site
```

`build.py` refuses an open pull request whose head was not fetched, and the workflow fails if any upstream tracker
name matches no formal-conjectures statement. The self-test plants one statement per status, compares the set of
(statement, status) pairs, and breaks four controls on purpose to show each is caught.

Apache-2.0.
