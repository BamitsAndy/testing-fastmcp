# Skills over MCP (Stage 06 findings, fastmcp 4.2.6)

Plan: [stage_04_06_composition_skills_plan.md](../plans/phase2/stage_04_06_composition_skills_plan.md).
Code: `src/oc_fastmcp/servers/skills_server.py`, `src/oc_fastmcp/skills_served/csv-analysis/`,
`experiments/06_skills/`, `tests/test_skills_server.py`, and the skills tests in `tests/test_composition.py`.

## What we tried
1. A `csv-analysis` skill (SKILL.md + `filters.md`) served by `fastmcp.skills.provider.SkillsDirectoryProvider`
   from `src/oc_fastmcp/skills_served/`. The deprecated `fastmcp.server.providers.skills` was not used.
2. Re-publishing the project's `.claude/skills/` read-only (`experiments/06_skills/republish_local.py`).
3. A dynamic `csv-datasets` skill: `DatasetSkillsProvider(SkillCatalogProvider)` rebuilds it from the
   data folder on every request.
4. CSV tools + skill in one server, plus `ResourcesAsTools` (`experiments/06_skills/csv_with_skill.py`).
   The shared gateway does the same by mounting.
5. Clients: `fastmcp list --skills`, `Client` + `SkillsClientExtension`, `read_skill` with and without the
   extension, `skill.to_directory` (`experiments/06_skills/read_skills.py`).
6. Host check in Claude Code (`oc-gateway` in `.mcp.json`): see "Claude Code" below.

## What worked (with commands)
- `uv run fastmcp list src/oc_fastmcp/servers/skills_server.py --skills` → `skill://csv-analysis/SKILL.md`
  (SKILL.md 2386 B, filters.md 1304 B) and `skill://csv-datasets/SKILL.md` (SKILL.md, schemas.json).
- The same skills, at the same URIs, through the gateway: `uv run fastmcp list src/oc_fastmcp/servers/gateway.py --skills`.
- `uv run python experiments/06_skills/read_skills.py [--install <dir>]`: with the extension,
  `skills/list` + `read_skill` (protocol 2026-07-28). Without it, `list_skill_resources()` + `read_skill`
  through the `_manifest` fallback. `--install` writes verified folders with `to_directory`.
- `uv run python experiments/06_skills/republish_local.py --check` serves `fastmcp-client-cli`,
  `fastmcp-server` and `csv-analysis` from two roots.
- `uv run python experiments/06_skills/csv_with_skill.py --check` → 13 tools including `list_resources` /
  `read_resource`, and `read_resource(uri="skill://csv-analysis/SKILL.md")` returns the skill as a tool result.
- Tests: SKILL.md read through a plain `Client(mcp)` (acceptance); invalid folders fail fast with a `Fix:`
  hint (acceptance); the dynamic skill follows `OC_FASTMCP_DATA_DIR` and sees a new CSV on the next
  request; `reload=True` picks up new folders and keeps the last good scan after a broken edit.

## Pieces of `fastmcp.skills`
| Piece | Use |
|---|---|
| `SkillsDirectoryProvider(roots, reload=False)` | Folders with `SKILL.md`; the first root wins a duplicate path; hidden folders skipped |
| `SkillCatalogProvider(skills)` | `Skill` objects. Subclass and override `load_skills()` (once per request) for dynamic skills |
| `SkillManifestProvider` | Manifests + lazy `read_file`, for skills stored elsewhere (DB, object store) |
| `Skill(name=, description=, instructions=, files=)` | An immutable authored skill. Also `from_directory`, `from_files`, `from_package`, `to_directory` |
| `SkillsClientExtension()` | Client opt-in for `skills/list` / `skills/get` (SEP-2640) |
| `client.read_skill(uri)` | A whole skill with digest checks. Works without the extension (`_manifest`) |

Any skills provider auto-registers `SkillsExtension` on its server. Each skill is served as
`skill://<path>/<file>` resources plus `skill://<path>/_manifest`.

## MCP-served vs installed in `.claude/skills/`
| | MCP-served | Installed folder |
|---|---|---|
| Source of truth | The server (always current; `reload` or dynamic) | A copy on disk (drifts) |
| Reaches | Any MCP client that reads resources or speaks SEP-2640 | Only agents that scan that folder |
| Dynamic content | Yes (`load_skills` per request) | No |
| Host surfaces it as a skill | Depends on the host. Claude Code: **no**, only as resources | Yes (Claude Code) |
| Bridge | `read_skill` + `to_directory` installs an MCP skill locally | `SkillsDirectoryProvider` publishes a local folder |

## `reload` dev workflow
`OC_FASTMCP_SKILLS_RELOAD=1 uv run fastmcp run src/oc_fastmcp/servers/skills_server.py --transport http --port 8765`.
Edits to SKILL.md files show up on the next request. A broken edit logs
`Keeping the last valid skills; ...` and keeps serving the previous scan. The env var reaches the server
because `fastmcp run` runs the file in its own process. With `fastmcp list/call file.py` it doesn't (see the
composition note, gotcha 4). The dynamic `csv-datasets` skill never needs reload.

## What didn't / gotchas
1. **A missing root is silently empty.** `SkillsDirectoryProvider(Path("sk"))` with a cwd-relative path that
   doesn't exist serves 0 skills, with no error. Only invalid folders raise. `build_skills_server` resolves the
   root from `__file__` and raises `FileNotFoundError` itself. (`test_missing_root_raises`)
2. **Proxied skills need `skills=True`.** `create_proxy(server)` forwards the `skill://` files, but
   `list_skills()` raises `The server does not advertise the Skills extension`.
3. **Namespaces rewrite skill URIs:** `mount(skills, namespace="team")` → `skill://team/csv-analysis/SKILL.md`.
   The gateway mounts the skills server without a namespace to keep the canonical URIs. Per the docs, a
   *provider* added with a namespace isn't discoverable: mount a server instead.
4. **ClientGroup.from_config can't declare client extensions**, so `group.list_skills()` returns `{}`. Build the
   clients yourself with `extensions=[SkillsClientExtension()]`, or use `read_skill(server, uri)`.
5. The Skills extension needs the modern protocol (2026-07-28), while `ctx.elicit` needs legacy mode. One
   connection can't use both (Stage 08).
6. Skill text names the tools bare (`count`). Through the gateway they're `csv_count`, so the skill says so.

## 4.2.6 versus docs differences
- The local 4.2.6 `servers/skills` page matches the source. `main` rewrote the page since the tag (its example
  is `issue-triage`, 4.2.6's is `release-notes`), so use the local docs.
- `fastmcp.server.providers.skills` (`SkillProvider`, `ClaudeSkillsProvider`, vendor presets) still works
  in 4.2, warns, and is removed in 4.3.

## Claude Code (S10)
Checked 2026-11-28, in a resumed session with `oc-gateway` approved:
1. ✅ `/mcp` → "Reconnected to oc-gateway". 13 tools, exposed as `mcp__oc-gateway__hello_*` / `mcp__oc-gateway__csv_*`.
2. ❌ **Not a Claude Code skill.** `/skills` reported "No changes", and `csv-analysis` / `csv-datasets` didn't join
   the session's skill list. Claude Code doesn't speak the SEP-2640 Skills extension: it sees skills only as resources.
3. ✅ `ListMcpResourcesTool(server="oc-gateway")` lists all 7 static resources (`csv://csv/datasets` + 6 `skill://`
   files, with the SKILL.md descriptions). `ReadMcpResourceTool` reads `skill://csv-datasets/SKILL.md`, the live
   dynamic table (people 200 rows, sales 1000). Resource templates aren't listed, but a known templated URI
   (`csv://csv/people/schema`) reads fine.
4. ✅ `@oc-gateway:skill://csv-analysis/SKILL.md` attached the full file to the prompt.
5. ✅ With the skill in context, "profile people" went straight to the workflow tool the skill recommends:
   `csv_profile_dataset(dataset="people", sample=3)` → 200 rows, 7 column profiles.
6. ✅ The gateway's server `instructions` ("read skill://csv-analysis/SKILL.md first") appear to the model under
   "MCP Server Instructions". That's the practical way to steer Claude Code to an MCP-served skill.

**Takeaway:** in Claude Code an MCP-served skill is a readable document, not an auto-loaded skill. To use one:
reference it from the server `instructions` or a tool description, `@`-mention it, or install it into
`.claude/skills/` with `read_skills.py --install .claude/skills` (the files are verified before writing).

## Host-support rows added
MCP-served skills, skill files as resources, `ResourcesAsTools`. See [host_support.md](host_support.md).

## Follow-ups (backlog)
- A sync script that installs MCP-served skills into `.claude/skills/` (`read_skill` + `to_directory`). S10
  showed Claude Code doesn't surface MCP skills natively, so this is the bridge. `read_skills.py --install` is the seed.
- `SkillManifestProvider` over a non-file store.
- opencode (09): does it read `skill://` resources, or does it need `ResourcesAsTools`?
