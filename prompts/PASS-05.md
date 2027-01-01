# PASS 05 | Competing Architectures

## Objective

Produce an independent, implementation-ready candidate architecture for a standalone, host-agnostic P-Stack harness using the accepted Pass 01–04 artifacts. Preserve required behavior and governance while reducing host coupling, discretionary inference and infrastructure dependencies.

Pass 06 compares independently derived candidates. This pass does not select a project-wide winner.

## Done

Submit one PR containing these five artifacts under `research/pass-05/<agent-id>/`.

| Artifact | Required contents |
|---|---|
| `ARCHITECTURE.json` | Stable component/interface IDs; proposed modules and public contracts; dependency direction; state and authority ownership; lifecycle transitions; host adapters; capability resolution; failure, recovery and versioning semantics. |
| `REQUIREMENT_TRACEABILITY.json` | Map every accepted behavior, transition, dependency and mandatory obligation to a component/interface, Pass 04 evidence and acceptance test. Classify each as `satisfied_by_design`, `unsupported` or `requires_proof`. |
| `VERIFICATION_PLAN.json` | Reproducible acceptance predicates, positive/negative fixtures, regression and host-compatibility tests, adversarial cases, ordered implementation slices, migration and rollback gates. |
| `EVIDENCE.jsonl` | Stable IDs for source observations, assumptions, design decisions and validation receipts. Record exact source locators and distinguish observed evidence from proposals. For runs, include UTC timestamp, command, exit status and raw output. |
| `REPORT.md` | Candidate, minimum viable implementation, comparison of materially different alternatives, trade-offs, unsupported obligations, operational dependencies/costs, risks and remaining proof. |

## Proof

- Trace every decision to an accepted requirement or labeled assumption. Do not invent capabilities or claim unverified equivalence.
- Compare at least two materially distinct architectures against the same immutable requirements. Evaluate behavioral fidelity, enforcement, portability, fault recovery, operational complexity, cost and inference dependence. State the evidence and trade-off behind each comparison; label estimates.
- Specify the invariant contracts independently of the host. Identify what the runtime enforces, what requires agent judgment, what authority controls execution, and how missing or incompatible capabilities are handled.
- Preserve mandatory authorization, isolation, stop, failure and verification obligations. No silent degradation. An unsupported or unverified mandatory obligation blocks architecture promotion even if this research submission is complete.
- Reuse existing mechanisms where they satisfy the contract. Justify each new component against a simpler alternative. Minimize services, adapters and model-specific coupling.
- Define observable acceptance tests for required behavior, including skipped/spoofed gates, absent capabilities, repeated failures and restart/recovery. Each implementation slice must end at a verifiable gate.
- Include rerunnable checks for requirement coverage, unique IDs, valid interfaces and evidence references. Report discrepancies and unresolved assumptions explicitly.
- Return `COMPLETE` if the candidate, alternatives, traceability and verification plan are fully specified and integrity checks pass. Unaccounted requirements or failed checks yield `PARTIAL`. Neither verdict establishes runtime readiness.

## What is known

- Accepted Pass 01 commit/directory: `<accepted-pass-01-commit-sha>`, `<accepted-pass-01-artifact-directory>`
- Accepted Pass 02 commit/directory: `<accepted-pass-02-commit-sha>`, `<accepted-pass-02-artifact-directory>`
- Accepted Pass 03 commit/directory: `<accepted-pass-03-commit-sha>`, `<accepted-pass-03-artifact-directory>`
- Accepted Pass 04 commit/directory: `<accepted-pass-04-commit-sha>`, `<accepted-pass-04-artifact-directory>`
- Research repo: [Samwise-x/pstack-strip](https://github.com/Samwise-x/pstack-strip).
- Research preparation commit: `f3f15b98040c602e778f39db0d3c5a9a8857e114`.
- Pinned upstream: `6806285baa693aa11896f68bdb1b9d12d54ff779`.
- Resolve all eight handoff fields before analysis. If any accepted input is unavailable, return `BLOCKED` and identify it.

- Repository-only source: the pinned, verified snapshot is under `upstream/source/` at commit `2c0f569f0ca6ccea09c038faf6a7cb09dbcc49cb`. Read `upstream/source/<upstream-relative-path>` directly; cite the original upstream path and pinned SHA. No submodule checkout is required for the 643 canonical files and 636 adjacent candidates. Record any source outside that scope as an access gap if you cannot fetch it.

## Constraints

- Work independently on `pass-05/<agent-id>`. Confine the PR diff to `research/pass-05/<agent-id>/`, including validation helpers.
- Do not inspect other Pass 05 submissions before completing your candidate.
- Preserve the upstream pin, canonical sources and accepted artifacts. Record source-backed discrepancies rather than rewriting earlier work.
- Design only. No production changes, installations, adapter implementation or edits to canonical skills. Run only explicitly authorized disposable experiments; otherwise mark experiments unrun.
- Pass 06 owns adversarial comparison, synthesis and final recommendation.
- Submit the PR against `main` for operator review. Return URL, head SHA, verdict and outstanding gaps. Stop at submission.
