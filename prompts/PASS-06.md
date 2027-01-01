# PASS 06 | Adversarial Evaluation & Synthesis

## Objective

Independently challenge every accepted Pass 05 architecture against the same pinned P-Stack behavior, dependency and capability contracts. Determine which design, if any, satisfies the mandatory obligations, and produce a defensible synthesis and implementation handoff.

No candidate earns acceptance by consensus, elegance, or an aggregate score that conceals a failed mandatory gate. All implementation and production promotion remain the operator's responsibility.

## Done

Submit one PR containing these six artifacts under `research/pass-06/<agent-id>/`.

| Artifact | Required contents |
|---|---|
| `ADVERSARIAL_MATRIX.json` | One record per candidate and obligation, with stable IDs, claim, counterexample or test, expected behavior, actual evidence, verdict and evidence IDs. Include cross-component risks and candidate-specific failure cases. |
| `REGRESSION_RESULTS.json` | Reproducible tests against the pinned upstream behavioral baseline and available candidate artifacts. Record expected/observed outcomes, negative controls, environment, execution status, raw evidence references and coverage. Distinguish `PASS`, `FAIL`, `UNVERIFIED` and justified `N/A`. |
| `SYNTHESIS.json` | Evidence-backed recommendation for subsequent implementation or explicit no-selection verdict; keep that recommendation distinct from runtime promotion. Trace each retained/grafted component to its candidate, requirement, test evidence, interface compatibility and unresolved risk. Include the final dependency/authority boundaries and ordered implementation gates. |
| `IMPLEMENTATION_PATCHES/` | Reviewable, unapplied patches and/or precise change specifications, each scoped to a verifiable vertical slice. Include target paths, base SHA, dependencies, acceptance predicates and rollback instructions. |
| `EVIDENCE.jsonl` | Stable source observations, test receipts and decision records. Include exact source/candidate revisions, file/line or object locators, command, UTC timestamp, exit status and raw output wherever applicable. |
| `REPORT.md` | Verdict, mandatory-gate outcomes, common comparison criteria, rejected claims, regression coverage, remaining risks, recommendation, and next authorized implementation step. |

## Proof

- Resolve and freeze the accepted candidate set before evaluation. Use the same requirements and comparison criteria for every candidate; record deviations explicitly. Do not let a preferred design change the rubric.
- Challenge each candidate's strongest claims with meaningful counterexamples. Test authority escalation, skipped/spoofed gates, unsupported host capabilities, duplicate/replayed execution, concurrent writes, state loss, restart, failures and fallback behavior where relevant.
- Verify mandatory obligations individually. A mandatory `FAIL` or `UNVERIFIED` blocks promotion. Treat `N/A` as valid only when the accepted scope or source establishes incompatibility, not when a test is inconvenient.
- Test observable behavior, not code shape, compilation, model self-report or skill-load claims. Use reproducible fixtures and a failing negative control. If a candidate is design-only, record the runtime gate as `UNVERIFIED`; do not manufacture a PASS.
- Compare behavioral fidelity, enforcement, host portability, recovery, complexity, operational cost and inference dependence using the common criteria from Pass 05. Separate measured values, estimates and unknowns. Rank only candidates eligible for promotion; do not average away blockers.
- Complete the independent candidate matrix before synthesis. Retain or graft components only when their behavior and interface compatibility are supported by evidence. Re-evaluate the synthesized design as a whole; component-level PASS does not establish end-to-end equivalence.
- Verify patches against their pinned base using non-applying checks where technically possible. Record any unrun checks. An apply-check is structural evidence, not behavioral proof.
- Include rerunnable integrity checks for candidate/requirement coverage, stable IDs, valid references, evidence locators, verdict consistency and patch applicability.
- Research verdict is `COMPLETE` when all accepted candidates and obligations are accounted for and integrity checks pass; otherwise `PARTIAL`. Separately return `PROMOTABLE` or `NOT_PROMOTABLE`. If no candidate meets the mandatory runtime gates, return `NOT_PROMOTABLE` with the smallest next proof required. A design may be recommended for operator-led implementation only if its unverified obligations, acceptance predicates and blockers are explicit. A complete research pass may legitimately produce no winner.

## What is known

- Accepted Pass 01 commit/directory: `<accepted-pass-01-commit-sha>`, `<accepted-pass-01-artifact-directory>`
- Accepted Pass 02 commit/directory: `<accepted-pass-02-commit-sha>`, `<accepted-pass-02-artifact-directory>`
- Accepted Pass 03 commit/directory: `<accepted-pass-03-commit-sha>`, `<accepted-pass-03-artifact-directory>`
- Accepted Pass 04 commit/directory: `<accepted-pass-04-commit-sha>`, `<accepted-pass-04-artifact-directory>`
- Accepted Pass 05 candidate set: `<candidate-id, commit-sha, artifact-directory>` for every accepted submission.
- Research repo: [Samwise-x/pstack-strip](https://github.com/Samwise-x/pstack-strip).
- Research preparation commit: `f3f15b98040c602e778f39db0d3c5a9a8857e114`.
- Pinned upstream: `6806285baa693aa11896f68bdb1b9d12d54ff779`.
- Resolve and verify all handoff inputs before evaluation. If an accepted input or candidate is missing, return `BLOCKED` and identify it.

- Repository-only source: the pinned, verified snapshot is under `upstream/source/` at commit `2c0f569f0ca6ccea09c038faf6a7cb09dbcc49cb`. Read `upstream/source/<upstream-relative-path>` directly; cite the original upstream path and pinned SHA. No submodule checkout is required for the 643 canonical files and 636 adjacent candidates. Record any source outside that scope as an access gap if you cannot fetch it.

## Constraints

- Work independently on `pass-06/<agent-id>`. Confine the PR diff to `research/pass-06/<agent-id>/`, including validation helpers.
- Preserve canonical sources, upstream pin, accepted earlier artifacts and candidate submissions. Record source-backed discrepancies instead of rewriting them.
- Use only authorized, isolated, disposable verification environments and fixtures. Do not modify live systems, install infrastructure, execute destructive actions or apply implementation patches.
- Submit patches as review artifacts, not applied changes. No merging, deployment or production promotion. Operator acceptance remains required.
- Submit the PR against `main`. Return URL, head SHA, research verdict, promotion verdict, principal blockers and recommended next gate. Stop at submission.
