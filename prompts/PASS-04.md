# PASS 04 | Existing Solution Discovery

## Objective

Identify existing, source-backed mechanisms capable of satisfying the behavioral requirements and host dependencies established in the accepted Pass 01–03 artifacts. Determine which requirements can be satisfied by native functionality, reused implementations, existing ports, or small adapters, and which remain genuine capability gaps.

Pass 05 must receive an evidence-backed set of options and constraints, not a preselected architecture.

## Done

Submit one independent pull request containing these five artifacts under `research/pass-04/<agent-id>/`.

| Artifact | Required contents |
|---|---|
| `SOLUTION_CATALOG.json` | Stable candidate IDs, official source, exact revision/version, relevant source paths, license, maintenance/adoption evidence, runtime and platform requirements, and documented interfaces. Distinguish upstream-supported features, third-party implementations and proposed adapters. |
| `CAPABILITY_EQUIVALENCE.json` | Map each accepted Pass 03 dependency and each individual required obligation/invariant to every credible candidate. Record a verdict per obligation, with evidence and caveats: `equivalent`, `partial`, `incompatible` or `unverified`. Compare inputs, outputs, authority, lifecycle, failure behavior, state, side effects and enforcement semantics. A candidate is fully equivalent only if every mandatory obligation is equivalent; no aggregate score can override a failed or unverified mandatory obligation. |
| `GAP_LEDGER.json` | Account for every replacement-required or unresolved dependency and its constituent obligations. Record searched mechanisms, why each was retained or rejected, missing capabilities, and the smallest outstanding evidence or experiment necessary to establish equivalence. |
| `EVIDENCE.jsonl` | Unique source observations and validation receipts. Preserve source URL, revision/version, path and line range where available, along with UTC timestamps, commands, exit status and raw outputs. |
| `REPORT.md` | Verdict, coverage counts, native reuse opportunities, genuine gaps, incompatible candidates, static-versus-runtime evidence, and the decision-relevant inputs for Pass 05. |

## Proof

- Start from the accepted dependency and behavior IDs. A candidate must address a named obligation, not merely have a familiar command or marketing claim.
- Investigate upstream's own adapters, generators and hooks first; then existing ports, native host capabilities, reusable open-source implementations and narrowly scoped adapters.
- Verify source directly against authoritative documentation, source code, schemas, release tags and tests. Pin the evidence to a revision or version where possible. Do not infer equivalence from terminology, a README claim, adoption or similarity alone.
- Distinguish an implemented capability from a proposed integration, and a source-supported property from behavior independently observed at runtime. Claim full equivalence only when the evidence covers every required invariant; otherwise report partial or unverified coverage.
- Check platform/runtime compatibility, credential or permission prerequisites, lifecycle control, licensing and operational dependencies. Cite current upstream star counts and maintenance evidence when recommending reusable third-party repositories; honor the operator's adoption threshold. Existing low-adoption ports may be analyzed as evidence, not promoted as recommendations.
- Compare all credible options against the same contract. Preserve explicit gaps instead of inventing a replacement or claiming an optional fallback satisfies a mandatory requirement.
- Include reproducible checks for dependency coverage, evidence resolution, candidate integrity and classification consistency. Record search scope and unresolved questions. Stop discovery for a requirement once credible source-backed candidates are documented or the bounded search across native, upstream and existing implementations is recorded with an explicit unresolved gap; do not continue searching indefinitely merely to force a match.
- Return `COMPLETE` when all accepted replacement obligations are investigated and accounted for, evidence checks pass and every gap is explicit. A documented incompatibility or unresolved equivalence is a finding, not a failure. Uninvestigated required scope or failed integrity checks yields `PARTIAL`.

## What is known

- Accepted Pass 01 commit/directory: `<accepted-pass-01-commit-sha>`, `<accepted-pass-01-artifact-directory>`
- Accepted Pass 02 commit/directory: `<accepted-pass-02-commit-sha>`, `<accepted-pass-02-artifact-directory>`
- Accepted Pass 03 commit/directory: `<accepted-pass-03-commit-sha>`, `<accepted-pass-03-artifact-directory>`
- Research repo: [Samwise-x/pstack-strip](https://github.com/Samwise-x/pstack-strip).
- Research preparation commit: `f3f15b98040c602e778f39db0d3c5a9a8857e114`.
- Pinned upstream: `6806285baa693aa11896f68bdb1b9d12d54ff779`.
- Resolve all six handoff fields to the accepted artifacts before analysis. If any is unavailable, return `BLOCKED` with the missing input.

- Repository-only source: the pinned, verified snapshot is under `upstream/source/` at commit `2c0f569f0ca6ccea09c038faf6a7cb09dbcc49cb`. Read `upstream/source/<upstream-relative-path>` directly; cite the original upstream path and pinned SHA. No submodule checkout is required for the 643 canonical files and 636 adjacent candidates. Record any source outside that scope as an access gap if you cannot fetch it.

## Constraints

- Work independently on `pass-04/<agent-id>`. Confine the PR diff to `research/pass-04/<agent-id>/`, including validation helpers.
- Preserve the upstream pin, canonical source and accepted artifacts. Report earlier-pass discrepancies rather than editing them.
- Research and evaluate existing mechanisms. Do not select the final architecture, change production systems, install services, rewrite P-Stack skills or implement adapters.
- Where runtime proof is necessary but unavailable, specify the smallest reproducible experiment and record `unverified`. Do not substitute a simulated result for observed production behavior.
- Submit the PR against `main` for operator review. Return its URL, head SHA, verdict and outstanding gaps. Stop at submission.
