# PASS 01 | Ground Truth

## Objective

Produce an independently reproducible, machine-readable inventory and dependency graph for P-Stack at the pinned upstream revision. Pass 02 will use the accepted graph to locate the source behind each behavior. A reviewer must be able to trace any edge to its evidence and determine which files each agent inspected.

## Done

Open one pull request containing these five artifacts under `research/pass-01/<agent-id>/`.

| Artifact                | Acceptance criterion                                                                                                                                                                                                                                                                                            |
| ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `SOURCE_MANIFEST.json`  | Record each of the 643 canonical files exactly once, keyed by repository-relative path, with Git mode, byte size and blob hash.                                                                                                                                                                                 |
| `DEPENDENCY_GRAPH.json` | Use stable node IDs. Each edge records `source`, `relation`, `target`, `resolution` and `evidence_ids`. Read each edge as **source → relation → target**. Use specific relations such as `invokes`, `requires_capability`, `reads`, `generates`, `validates` or `links_to`. Document the vocabulary used.       |
| `COVERAGE_LEDGER.json`  | Give every canonical file an inspection result, including files with zero edges, binary assets and unreadable files. Give each adjacent candidate a disposition of `confirmed`, `excluded` or `unresolved`, with the basis for that decision. Track additional targets discovered during inspection separately. |
| `EVIDENCE.jsonl`        | Give each evidence record a stable ID. Record source observations and append timestamped validation runs with the command, exit status and raw output.                                                                                                                                                          |
| `REPORT.md`             | State the verdict, extraction method, scope, coverage counts, validation results and outstanding gaps. Explain how another reviewer can reproduce the artifacts from the two pins.                                                                                                                              |

## Proof

- Reconcile **paths, modes, sizes and blob hashes** against the pinned Git tree. Report missing, extra, duplicate and mismatched records. Separately report how many files were actually inspected.
- Cite each asserted relationship at its **origin** using the upstream SHA, path, blob hash and exact line range. For a binary or Git tree entry, use its object identity and the source location that refers to it.
- Preserve the distinction between a **documentation link**, an **instruction the host or agent must follow**, and an **executable call**. For example, a playbook requiring a read-only worker supports `requires_capability`. Claim runtime enforcement only when the cited source establishes it.
- Follow evidenced references beyond the 636 candidates when necessary. For an external tool or service, record the boundary where P-Stack refers to it. For a computed target, record the expression, its location and what remains unresolved.
- Supply repeatable checks for inventory equality, ledger coverage, unique node IDs, valid edge endpoints and resolvable evidence IDs. A reviewer must be able to rerun the extraction and checks from the PR. Include any helper scripts used alongside the five artifacts.
- Report `COMPLETE` when coverage and integrity checks pass and every observed unresolved reference is accounted for. Report `PARTIAL` if source access, inspection or a failed check leaves a coverage gap. Submit the evidence in either case.

## What is known

- Research repository and branch point: [`Samwise-x/pstack-strip` at `2c0f569f0ca6ccea09c038faf6a7cb09dbcc49cb`](https://github.com/Samwise-x/pstack-strip/commit/2c0f569f0ca6ccea09c038faf6a7cb09dbcc49cb).
- Authoritative upstream source: [`cursor/plugins` at `6806285baa693aa11896f68bdb1b9d12d54ff779`](https://github.com/cursor/plugins/tree/6806285baa693aa11896f68bdb1b9d12d54ff779). The `pstack/` tree is `defc4895e1ba72b7192d051a9560ee9d0c6ad363`.
- Read `UPSTREAM_BASELINE.md` and `UPSTREAM_INVENTORY.json`.
- Repository-only source: the pinned, verified snapshot is under `upstream/source/` at commit `2c0f569f0ca6ccea09c038faf6a7cb09dbcc49cb`. Read `upstream/source/<upstream-relative-path>` directly; cite the original upstream path and pinned SHA. No submodule checkout is required for the 643 canonical files and 636 adjacent candidates. Record any source outside that scope as an access gap if you cannot fetch it.
- The 24 extracted principle skills are a subset. The full research scope starts with all 643 tracked `pstack/` files. The 636 adjacent entries are candidates awaiting examination.

## Constraints

- Work independently from the pinned research baseline on `pass-01/<agent-id>`. Use a unique agent ID for both branch and artifact directory.
- Limit writes to your pass directory. Preserve the upstream submodule pin, existing manifests and original principles.
- Conduct static source analysis. Record what the source declares, what it references and where the evidence ends. Reserve behavioral decomposition, replacement selection and architecture for their assigned passes.
- Submit the PR against `main` with the verdict and evidence summary. Leave acceptance and merge to the operator. Stop after returning the PR URL and head commit SHA.
