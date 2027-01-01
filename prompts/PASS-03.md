# PASS 03 | Host Dependency Isolation

## Objective

Establish a complete, evidence-backed classification of P-Stack's host dependencies at the pinned upstream revision. Use the accepted Pass 01 dependency graph and Pass 02 behavior contracts to distinguish portable engineering logic from host-specific mechanisms.

The deliverable must let Pass 04 investigate replacements against explicit behavioral requirements, rather than matching tool names or superficial syntax.

## Done

Submit one independent pull request containing these five artifacts under `research/pass-03/<agent-id>/`.

| Artifact | Required contents |
|---|---|
| `HOST_DEPENDENCIES.json` | One record per distinct host dependency. Include stable ID, exact upstream symbol or mechanism, category, owning source, affected behavior/transition IDs, required capability, inputs, outputs, lifecycle semantics (state, identity, isolation, permissions, timing, failure and cancellation where specified), necessity and evidence IDs. |
| `PORTABILITY_BOUNDARIES.json` | Classify the observed binding as `host_neutral`, `host_bound` or `unresolved`. Separately record portability status as `no_replacement_needed`, `replacement_required`, `documented_host_exclusive` or `unknown`. Record invariant behavior, permitted variation and the consequence of absence. Host exclusivity requires source evidence; lack of a known replacement is not proof of impossibility. |
| `COVERAGE_LEDGER.json` | Account for every accepted Pass 01 dependency edge and Pass 02 behavior contract and lifecycle transition, including those with no host coupling. Record each inspected host-linked source, its disposition and corresponding dependency IDs. Identify transitive, dynamic and previously undiscovered dependencies separately. |
| `EVIDENCE.jsonl` | Unique source observation IDs and append-only validation receipts, including UTC timestamp, command, exit status and raw output. |
| `REPORT.md` | Verdict, scope, classification counts, unresolved dependencies, discrepancies in earlier passes and the exact capability requirements Pass 04 must investigate. |

## Proof

- Cite each dependency at its origin using the pinned upstream SHA, repository-relative path, Git blob hash, exact line range and applicable Pass 01/02 IDs.
- Classify by function and necessity, not mere occurrence of the word Cursor. Distinguish vocabulary, paths, manifests, models, tool schemas, agent roles, delegation, isolation, lifecycle hooks, permissions, scheduling, observability, UI surfaces and external integrations.
- Trace each dependency to the behavior it enables or constrains. Specify whether it is mandatory, default, optional or conditional. Record fallbacks, degraded behavior, and absence semantics where the source defines them.
- Separate instructional obligations from actual host enforcement. A request to run a check, a host capability that can run it, and a mechanism that blocks progression without it are distinct claims.
- Account for indirect coupling: generated adapters, runtime discovery, dynamic model selection, host-specific files, dependencies inherited from sibling plugins and scripts that invoke host capabilities.
- Define the classification vocabulary, decision rules and stable ID convention; list the obligations any eventual replacement must preserve without claiming equivalence. Include rerunnable checks for coverage, unique IDs, valid references and resolvable evidence. Report contradictions and unresolved semantics explicitly.
- Return `COMPLETE` only when all accepted inputs are accounted for, all relevant sources have been inspected and integrity checks pass. Unresolved but documented semantics may remain. Unread or unaccounted scope yields `PARTIAL`.

## What is known

- Accepted Pass 01 commit: `<accepted-pass-01-commit-sha>`
- Accepted Pass 01 artifact directory: `<accepted-pass-01-artifact-directory>`
- Accepted Pass 02 commit: `<accepted-pass-02-commit-sha>`
- Accepted Pass 02 artifact directory: `<accepted-pass-02-artifact-directory>`
- Research preparation commit: `f3f15b98040c602e778f39db0d3c5a9a8857e114`.
- Pinned upstream: `6806285baa693aa11896f68bdb1b9d12d54ff779`.
- Resolve the four handoff fields before analysis. If any accepted input is unavailable, return `BLOCKED` and identify the missing input.

- Repository-only source: the pinned, verified snapshot is under `upstream/source/` at commit `2c0f569f0ca6ccea09c038faf6a7cb09dbcc49cb`. Read `upstream/source/<upstream-relative-path>` directly; cite the original upstream path and pinned SHA. No submodule checkout is required for the 643 canonical files and 636 adjacent candidates. Record any source outside that scope as an access gap if you cannot fetch it.

## Constraints

- Work independently on `pass-03/<agent-id>`. Keep the PR diff confined to `research/pass-03/<agent-id>/`, including validation helpers.
- Preserve the upstream pin, canonical sources and accepted earlier-pass artifacts. Record discrepancies rather than silently changing them.
- Conduct static source analysis. Label claims that require runtime observation.
- Do not select replacements, design competing architectures, rewrite skills or implement adapters. Those belong to later passes.
- Submit the PR against `main` for operator review. Return the PR URL, head SHA, verdict and outstanding gaps. Stop at submission.
