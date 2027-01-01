# PASS 01 ground truth — P-Stack pinned inventory and dependency graph

- **Agent:** `0a9f8dcb`
- **Verdict:** **PARTIAL**
- **Analysis date:** 2027-01-01 (UTC)
- **Scope:** static source analysis only; no P-Stack code was executed.

## Verdict and reason

The inventory, snapshot, ledger, graph, and evidence integrity checks pass. All 643 canonical files were inspected, all 636 adjacent candidates have a disposition and basis, and every graph edge has an origin and resolvable evidence ID.

This is **PARTIAL**, not `COMPLETE`, because 301 observed targets remain runtime/computed expressions rather than concretely resolved files. Each is recorded with its expression, origin, resolution, and ledger disposition, but a concrete dependency target is not claimed. External commands, services, host capabilities, and user-local paths are boundaries, not inspected upstream dependencies. No unresolved static edge or unreadable canonical file remains; the outstanding gap is concrete resolution of computed/external targets, not missing source access.

## Pins and source boundary

| Pin | Value | Use |
|---|---|---|
| Direct research baseline | `f3f15b98040c602e778f39db0d3c5a9a8857e114` | Controls this pass, as directed in the commissioning message. |
| Prompt-file research baseline | `2c0f569f0ca6ccea09c038faf6a7cb09dbcc49cb` | `prompts/PASS-01.md` names this different commit; preserved as a discrepancy, not silently substituted. |
| Snapshot checkout | `52ede4575f5a45deb2d5b3598d72977568dd0708` | Actual checkout containing the self-contained verified snapshot. |
| Upstream commit | `6806285baa693aa11896f68bdb1b9d12d54ff779` | `cursor/plugins` source revision. |
| P-Stack tree | `defc4895e1ba72b7192d051a9560ee9d0c6ad363` | Recursive `pstack/` tree identity. |

The authoritative bytes are read from `upstream/source/<upstream-relative-path>`. The upstream submodule remains uninitialized at `-6806285baa693aa11896f68bdb1b9d12d54ff779`; it was not initialized, modified, or used as a substitute for the snapshot. The full upstream monorepo is not in scope. GitHub API reads were used only for pinned tree metadata and the five referenced blobs listed below.

## Extraction method

`helpers/extract.py` is a standard-library static extractor. It:

1. Reads the checked-in inventory and vendor manifest, reads every vendored file as bytes, computes byte size and Git blob SHA-1, and records Git mode and access/inspection state.
2. UTF-8-decodes text for static scans; binary assets are hashed and inspected without text extraction.
3. Fetches the non-truncated recursive tree at the pinned upstream commit when `--fetch-tree` is used, reconciles paths/modes/sizes/blob hashes, and fetches referenced upstream blobs outside the snapshot with identity checks.
4. Extracts static imports, Markdown links/images, named file/skill/agent references, nearby imperative instructions, executable/process calls, package declarations, CI commands/triggers, shell command positions, and explicit host-capability/configuration declarations.
5. Resolves context-relative paths against the source file, skill root, `pstack/`, and repository root as appropriate. Globs are expanded only against the pinned tree when evidence supports doing so; CI trigger patterns are retained rather than over-expanded.
6. Records documentation links separately from instructions and executable calls. Every edge has `source → relation → target`, an origin with upstream SHA/path/blob/exact line range, and evidence IDs. Runtime enforcement is always `not_asserted` unless source proof exists; this extraction does not infer it.

The relation and resolution vocabularies are embedded in `DEPENDENCY_GRAPH.json`. The graph uses stable `file:`, `tree:`, `external:`, `capability:`, `computed:`, and (when needed) `unresolved:` node IDs. `helpers/validate.py` independently checks the artifacts; it does not execute source code.

## Coverage and reconciliation

| Measure | Result |
|---|---:|
| Canonical files in manifest / inventory | **643 / 643** |
| Canonical bytes | **6,598,249** |
| Canonical Git modes | **638 × `100644`, 5 × `100755`** |
| Canonical files actually inspected | **643** |
| Canonical binary files | **7** |
| Canonical unreadable files | **0** |
| Canonical files with zero extracted edges | **438** |
| Adjacent candidates inspected and dispositioned | **636 / 636** |
| Candidate dispositions | **636 confirmed, 0 excluded, 0 unresolved** |
| Candidate groups | **630 harness, 3 cursor-team-kit, 2 scripts, 1 .github** |
| Vendored snapshot files | **1,280 / 1,280** |
| Additional followed upstream blobs | **5** |
| Additional vendored license | **1** (`cursor-team-kit/LICENSE`) |
| Total file-inspection evidence records | **1,285** |
| Graph nodes / edges | **1,751 / 2,198** |
| Evidence records after recorded validation runs | **3,578** |

The 636 candidate dispositions mean “inspected and accounted for in the adjacent/generated scope,” not “byte-identical to a canonical file.” An independent byte comparison of the 629 mapped harness files found **604 identical** and **25 generated differences**: 23 skill files add the Claude Code adapter instruction, while the README and `docs/guide/07-overnight.md` differences are the generator’s link rewrites. `harness/pstack/README.md` is the separately generated wrapper. No mapped harness candidate was left without a disposition.

The five additional upstream blobs inspected beyond the 1,280 vendored files are:

- `.claude-plugin/marketplace.json`
- `.cursor-plugin/marketplace.json`
- `scripts/check-new-plugin-pr.mjs`
- `scripts/test/check-new-plugin-pr.test.mjs`
- `scripts/validate-plugins.mjs`

The full pinned recursive tree contained 7,675 entries and was not truncated. Its `pstack` tree SHA matches the pin. The API scope check covered 1,285 in-scope/followed blobs (643 canonical + 636 candidates + one additional license + five followed blobs), with zero missing or mismatched records. The other 4,039 blobs in the full monorepo are explicitly out of scope; they are not silently treated as inspected dependencies.

## Graph summary

Node types: 1,285 file, 309 computed, 126 external, 17 capability, and 14 tree nodes. There are zero `unresolved` nodes and zero edges with `unresolved` resolution.

| Relation | Edges |
|---|---:|
| `references` | 603 |
| `imports` | 423 |
| `links_to` | 351 |
| `invokes` | 340 |
| `reads` | 219 |
| `generates` | 125 |
| `validates` | 87 |
| `requires_capability` | 24 |
| `mentions_capability` | 19 |
| `declares` | 7 |

Resolutions: 1,261 `resolved`, 509 `external_boundary`, 301 `computed_unresolved`, 122 `resolved_glob`, and 5 `pattern_retained`.

The 301 computed-unresolved ledger entries comprise 259 file, 20 path, 13 command, 7 URL, and 2 module expressions. Examples include `process.env.JAVA ?? "java"`, `argv[0]`, `input.file`, runtime-selected output paths, and parameterized URLs. Five CI/reference globs are retained as patterns; three other globs were expanded against the pinned tree. These boundaries are itemized in `COVERAGE_LEDGER.json` and linked to source observations in `EVIDENCE.jsonl`.

## Validation results

Repeatable checks cover inventory equality, snapshot and optional API reconciliation, ledger coverage, unique node/edge IDs, valid edge endpoints, documented relations/resolutions, origin completeness, evidence-ID resolution, source line ranges/excerpts, and validation-run shape.

| Timestamp (UTC) | Command | Exit | Evidence ID |
|---|---|---:|---|
| 2027-01-01T22:56:30Z | `python3 research/pass-01/0a9f8dcb/helpers/extract.py --fetch-tree` | 0 | `ev-validation-049ff836e01ecb6b15adae64` |
| 2027-01-01T22:56:32Z | `python3 research/pass-01/0a9f8dcb/helpers/validate.py --api --record --require-validation-runs` | 0 | `ev-validation-130d05b3e89e15be858ff101` |
| 2027-01-01T22:56:33Z | `python3 research/pass-01/0a9f8dcb/helpers/validate.py --api --record --require-validation-runs` | 0 | `ev-validation-15523669574347524fb8968c` |
| 2027-01-01T22:56:42Z | `python3 research/pass-01/0a9f8dcb/helpers/validate.py --api --record --require-validation-runs` | 0 | `ev-validation-7b8c210cca557bafb570feeb` |

Each row’s raw stdout/stderr is stored in the corresponding `validation_run` record in `EVIDENCE.jsonl`. The records are append-only; a checker’s raw output describes the state at invocation, before its own record is appended. After the final append, the file contains 2,289 source observations, 1,285 file inspections, and 4 validation runs.

Final audit results: inventory **PASS**, ledger **PASS**, graph **PASS**, evidence **PASS**, API tree/pins **PASS**. Missing, duplicate, and mismatched in-scope records: **0**. Actual canonical inspection count: **643**.

## Outstanding gaps and boundaries

- **301 computed targets** remain without a concrete pinned-file target. They are not silently dropped or marked resolved; their expressions and origins are retained for a later pass.
- External tools/services, user-local paths, and host capabilities are recorded as boundaries. Their runtime availability and enforcement were not tested or asserted.
- The unrelated remainder of the Cursor plugins monorepo was not inspected. Only evidenced references beyond the candidate set were followed.
- The prompt-file and direct research-baseline SHAs differ; both are preserved above and in `SOURCE_MANIFEST.json`.

## Reproduction

From the repository root, use the direct research pin `f3f15b98040c602e778f39db0d3c5a9a8857e114`, the upstream commit `6806285baa693aa11896f68bdb1b9d12d54ff779`, and the `pstack/` tree `defc4895e1ba72b7192d051a9560ee9d0c6ad363`. The verified snapshot is already present under `upstream/source/`; do not initialize or alter the submodule. If reconstructing a clean research checkout, fetch the direct baseline and the prompt-file/vendor baseline `2c0f569f0ca6ccea09c038faf6a7cb09dbcc49cb` separately, and use the snapshot checkout `52ede4575f5a45deb2d5b3598d72977568dd0708` for the bytes used here.

```bash
# Full reproducible run: static extraction, live pinned-tree reconciliation,
# independent checks, and timestamped raw-output records.
python3 research/pass-01/0a9f8dcb/helpers/validate.py --extract --api --record --require-validation-runs

# Offline checks of an already generated artifact set (after a recorded run).
python3 research/pass-01/0a9f8dcb/helpers/validate.py --require-validation-runs
```

For extraction alone, use `python3 research/pass-01/0a9f8dcb/helpers/extract.py --fetch-tree`. That option requires access to the GitHub API. Without it, extraction is explicitly `offline_inventory_only` and must not be described as API-verified. Extraction rewrites `SOURCE_MANIFEST.json`, `DEPENDENCY_GRAPH.json`, `COVERAGE_LEDGER.json`, and `EVIDENCE.jsonl`; use the validator’s `--extract --record` mode (or record a subsequent check) to restore timestamped validation-run records. `REPORT.md` is the human-readable summary and should be updated if the coverage or unresolved-target counts change.

Helper scripts are included at `helpers/extract.py` and `helpers/validate.py`.
