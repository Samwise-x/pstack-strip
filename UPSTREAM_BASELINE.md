# Upstream baseline

Pinned upstream: [cursor/plugins at 6806285baa693aa11896f68bdb1b9d12d54ff779](https://github.com/cursor/plugins/tree/6806285baa693aa11896f68bdb1b9d12d54ff779)

This separate repository starts from 24 unmodified upstream principle skills. The authoritative full source is the pinned upstream repository, not the extracted subset. `UPSTREAM_INVENTORY.json` lists every tracked PStack file, mode, Git blob hash, and size at this revision, plus a separate candidate inventory of adjacent harness and validation files. The inventory is source-derived; it is not yet the dependency graph.

## Work from the same baseline

- Use one branch per agent or assigned research pass. Keep `main` unchanged until the operator reviews the PR.
- Read the upstream file at the exact pinned revision, not the moving default branch. For example: `https://github.com/cursor/plugins/blob/6806285baa693aa11896f68bdb1b9d12d54ff779/pstack/README.md`.
- For a complete local checkout, run `git submodule update --init upstream/cursor-plugins` from this repository. Do not alter the pinned submodule or upstream source during research.
- Keep each agent's output in a clearly named pass directory or uniquely owned file. Cite source file paths, line ranges and revision; report gaps as unknown, not inferred facts.

## Scope boundary

Pass 01 is ground truth: source inventory and dependency graph. Later passes await accepted inputs from earlier passes. This preparation does not select replacement mechanisms, modify upstream code, or approve a new runtime architecture.
