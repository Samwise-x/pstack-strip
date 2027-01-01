# Upstream baseline

Pinned upstream: [cursor/plugins at 6806285baa693aa11896f68bdb1b9d12d54ff779](https://github.com/cursor/plugins/tree/6806285baa693aa11896f68bdb1b9d12d54ff779)

This separate repository starts from 24 unmodified upstream principle skills. The authoritative full source is the pinned upstream repository, not the extracted subset. A verified, checked-in snapshot of all 643 canonical PStack files and all 636 identified adjacent candidates is available under `upstream/source/` (plus the sibling license). Its paths mirror upstream repository-relative paths. `UPSTREAM_INVENTORY.json` lists every tracked PStack file, mode, Git blob hash, and size at this revision, plus a separate candidate inventory of adjacent harness and validation files. The inventory is source-derived; it is not yet the dependency graph.

## Work from the same baseline

- Use one branch per agent or assigned research pass. Keep `main` unchanged until the operator reviews the PR.
- For repository-only agents, read `upstream/source/<upstream-relative-path>` directly. Use the inventory to verify original mode, size and Git blob hash. Cite the upstream-relative path and pinned revision, not the working-copy prefix. For example: `https://github.com/cursor/plugins/blob/6806285baa693aa11896f68bdb1b9d12d54ff779/pstack/README.md`.
- The submodule is an optional external reference for files outside the vendored scope; do not initialize it merely to read the snapshot. For a complete upstream checkout, run `git submodule update --init upstream/cursor-plugins` from this repository. Do not alter the pinned submodule or upstream source during research.
- Keep each agent's output in a clearly named pass directory or uniquely owned file. Cite source file paths, line ranges and revision; report gaps as unknown, not inferred facts.

## Scope boundary

Pass 01 is ground truth: source inventory and dependency graph. Later passes await accepted inputs from earlier passes. This preparation does not select replacement mechanisms, modify upstream code, or approve a new runtime architecture.
