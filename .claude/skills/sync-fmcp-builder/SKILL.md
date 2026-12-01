---
name: sync-fmcp-builder
description: Sync oc_fastmcp's findings, helpers and docs snapshot into the fmcp-builder repo (D:/git/fmcp-builder), processing only what changed since the last sync. Use after a stage adds findings or code, or after a fastmcp version bump.
---

# Sync oc_fastmcp → fmcp-builder

Files here: `sync-state.toml` (paths, `last_source_commit`, versions), `source-map.md` (every source
path → target module or concept ids, transforms, duplicates, exclusions with reasons),
`scripts/delta.py`. Concept conventions live in fmcp-builder: `knowledge/practices/okf-conventions.md`.
OKF syntax: `D:/git/open-knowledge-format/skills/okf-generate/SKILL.md`, except this bundle skips
provenance (no `sources`, `generated`, `verified`). Don't fetch another OKF copy.

## Procedure
1. `uv run python .claude/skills/sync-fmcp-builder/scripts/delta.py` (it refuses while non-excluded
   files are dirty). Note the HEAD it prints.
2. **Mapped code:** port each change to its target with the Transforms table; port or add tests.
3. **Knowledge sources:** for each new or changed finding:
   - `uv run fmcp-knowledge search "..."` in fmcp-builder; update the existing concept, keep its id;
   - new finding → new concept in the mapped topic; self-contained, no demo references;
   - overturned → `status: deprecated` + `superseded_by` (never delete);
   - surprising behaviour → a pin in `tests/known_issues/` naming the concept id;
   - keep concepts agents added in fmcp-builder (`fmcp-record-finding`): merge, don't overwrite.
4. **Unmapped:** decide (map, knowledge source or excluded with a reason) and record it in
   `source-map.md`. `delta.py --inventory` must show 0 unmapped.
5. **fastmcp pin bump:** follow fmcp-builder's `knowledge/practices/version-bump.md` (refetch with
   `python -m fmcp_builder.docs.fetch --prune --force`, re-lock, re-export the three requirement
   files, run the pins, re-stamp `x-fmcp-fastmcp` on re-verified concepts).
6. In fmcp-builder: `uv run fmcp-knowledge index`, `uv run python tools/okf/validate.py knowledge
   --strict` (or this repo's copy under `D:/git/open-knowledge-format`), `uv run pytest`,
   `uv run ruff check .`. In oc_fastmcp: `uv run pytest`, `uv run ruff check .`.
7. Add a `## YYYY-MM-DD` entry to `knowledge/log.md` (newest first), set `last_source_commit` and
   `last_sync` in `sync-state.toml`, then remind the user to commit **both** repos.

## Learned in the initial build (2026-12-01)
- `ruff format .` also reformats Python blocks inside Markdown (ruff 0.17); harmless.
- A YAML error in a concept's frontmatter silently drops it: quote descriptions containing `: `.
  `tests/test_bundle.py` and the strict validator catch it.
- Offline installs: `uv sync --find-links` ignores a wheelhouse
  (`knowledge/practices/uv-sync-ignores-find-links.md`).
- Vendor skills are copied byte-identical; `skills-lock.json` digests are checked by `tests/test_vendor.py`.
