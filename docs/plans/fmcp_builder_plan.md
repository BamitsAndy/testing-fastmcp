# Plan: `D:\git\fmcp-builder`, a FastMCP 4.2.6 builder kit distilled from oc_fastmcp

## Context
oc_fastmcp (the repo at `D:\git\testing-fastmcp`, package `oc_fastmcp`) has spent Stages 01–08 collecting FastMCP 4.2.6 findings, gotchas, helpers and a version-matched local docs server. That knowledge is spread over CLAUDE.md, `docs/reference/*.md`, the stage plans and the phase 2 review. Some of it is repeated up to 11 times, and it is mixed with CSV-demo and stage-history material.

The user wants a separate local repo, `D:\git\fmcp-builder` (the folder exists and is empty), that future agents can use to build FastMCP capabilities. It has these requirements:
- It runs in a **segregated environment with no network access**.
- **opencode with local LLMs** is the only harness. Document MCP config for both stdio and HTTP with examples, but don't ship an `opencode.json`.
- The local docs server and docs are a must. Commit the docs snapshot.
- Requirements go in standard formats. No vendored binaries.
- Ship only scripts that are general enough to be useful outside tests.
- All non-vendor knowledge goes into an **OKF bundle, v0.3** (the newest; development moved to `github.com/open-knowledge-format/open-knowledge-format`). Tune it for retrieval and skip provenance fields.
- The migration must be **re-runnable**. A sync skill **in oc_fastmcp** captures the procedure, and only the changes since the last sync get processed.

## Step 0: preconditions (before any other activity)
1. Save this plan in oc_fastmcp as `docs/plans/fmcp_builder_plan.md`, following the repo's convention for stage plans. (Done.)
2. Commit the pending changes and the plan. (Done 2026-12-01 as `6f94608 "Add fastmcp builder plan"`.) That commit, or HEAD at build time if later commits touch only excluded paths, becomes the first `last_source_commit`.
3. `git init -b master` in `D:\git\fmcp-builder`. I won't commit the build itself and will end with the exact commit command.

## OKF source: the local checkout only
- Use `D:\git\open-knowledge-format` (commit `527e81a`, 2026-11-18, SPEC v0.3). Don't clone or download another copy.
- Authoring reference: `skills/okf-generate/` (SKILL.md, `references/frontmatter.md`, `references/templates.md`). This project overrides its provenance and trust rules: no `sources`, `generated` or `verified`.
- The validator is `skills/okf-generate/scripts/validate.py`. Copy it into fmcp-builder `tools/okf/` together with the repo's `LICENSE.md` (Apache-2.0).
- `okf-consume` isn't shipped. Its output is built around trust tiers, which this bundle doesn't use. The `fmcp-knowledge` CLI and the MCP tools cover reading the bundle.

## Skill rules (apply to every skill this plan writes)
- **Concise.** A skill holds instructions, links to resources, and pointers to where knowledge lives: concept ids, `search_knowledge` queries, `search_docs` queries, vendor doc paths.
- **No knowledge in skills.** A fact goes in the vendor docs (link to it) or the knowledge bundle (link to the concept). Only material that is purely procedural, such as a script or a template, stays as a resource file inside the skill folder.
- **Atomic.** Each skill does one job. Its description says when to use it, and it links to its siblings instead of repeating them.
- **Concept ids** are written as backticked `topic/slug` and resolve to `knowledge/topic/slug.md`. The "skills stay lean" test parses this syntax.
- **Vendor skills** (`fastmcp-server`, `fastmcp-client-cli`) contain knowledge, and `fastmcp-server` tells the agent to fetch the online docs index. They become **vendor reference docs** rather than active skills:
  - copied byte-identical to `vendor/fastmcp-skills/`, with `skills-lock.json`; its `wellKnownDigest` is the plain sha256 of each `SKILL.md` (verified 2026-12-01), while `computedHash` uses an undocumented algorithm and isn't checked;
  - indexed by `search_docs` as their own section;
  - linked from the atomic skills that cover the same ground.

## Target layout
```
fmcp-builder/
  AGENTS.md            compact agent rules (opencode reads it): uv, version pin, lookup order
                       (knowledge → docs → installed source), helpers list, definition of done
  README.md            human guide: offline install, servers, helpers, layout
  pyproject.toml       PEP 621; fastmcp[apps,code-mode]==4.2.6, psutil, pyyaml; uv_build;
                       scripts fmcp-serve, fmcp-knowledge; dev: pytest, pytest-asyncio, pytest-timeout, ruff
  .python-version      3.13
  uv.lock
  requirements.txt     uv export --format requirements.txt --no-emit-project --no-dev -o requirements.txt
  requirements-dev.txt uv export --format requirements.txt --no-emit-project --all-groups -o requirements-dev.txt
  pylock.toml          PEP 751 (uv export --format pylock.toml --no-emit-project -o pylock.toml)
  serve.toml           example registry: fmcp-docs (8767), smoke (8765)
  serve.ps1, serve.sh  wrappers → `uv run --project <dir> fmcp-serve`
  .gitignore, .gitattributes (LF for .agents/skills/**, vendor/**, knowledge/**, *.sh)
  .agents/skills/      atomic project skills; opencode scanning .agents/skills is unverified
                       (Stage 09 hasn't run): confirm against the installed opencode, fallback .opencode/skills/
  src/fmcp_builder/
    paths.py           repo-root resolution: FMCP_ROOT, then markers from cwd and __file__,
                       with a clear error (the __file__ route needs the editable install, uv's default)
    docs/index.py      DocsIndex + BM25 + MDX cleaner (from lib/docs_index.py; DOCS_URL, REPO_BLOB_URL,
                       SKIP_DIRS and nav version become constructor parameters)
    docs/fetch.py      fetch_docs, generalised: --dest (default vendor/fastmcp-docs/v<ver>), repo URL and
                       tag pattern as parameters, importlib.metadata version, adds /LICENSE to the sparse
                       set, --prune (drops .git, docs/v2, docs/v3)
    knowledge.py       OKF reader: frontmatter, concept ids, BM25 weighted on title, description and
                       tags; link resolution (relative and /-rooted); `index` regenerates the index.md
                       files; CLI `fmcp-knowledge search|read|index`
    servers/docs.py    MCP server "fmcp-docs": search_docs, read_page, list_sections, docs_version
                       (vendor docs) + search_knowledge, read_knowledge (the OKF bundle; read adds a
                       "Links" footer with the resolved concept ids and titles); resources docs://{path*},
                       knowledge://{id*}; instructions say "check knowledge for gotchas first".
                       Env vars FMCP_DOCS_DIR, FMCP_KNOWLEDGE_DIR (defaults: vendor/fastmcp-docs/v<ver>,
                       knowledge/ under the repo root)
    servers/smoke.py   from hello.py: greet/add plus a read-only `echo` (readOnlyHint), for checking an
                       environment, for launcher tests and as the gate/discovery test target
    serve/launcher.py  oc-serve → fmcp-serve (child module from __spec__.name, registry from cwd or
                       FMCP_SERVE_REGISTRY, state dir FMCP_SERVE_STATE, prefix "fmcp-")
    generator/         core.py, provider.py, __main__.py ported as-is (imports renamed)
    hil/ask.py         from experiments/08_hil/hil_ask.py (dual-era ask, is_modern, client_can_elicit)
    hil/gate.py        ConfirmGate without the demo server or sys.path hack
    hil/scripted.py    ScriptedHandler, DECLINE, CANCEL (client-side test helper)
    skills.py          build_skills_server(root, instructions, reload, extra_providers), which
                       fails fast on a missing root
    discovery.py       apply_discovery(server, mode), from gateway.py
    probes.py          apps_probe (from experiments/07_apps/host_check.py) + hil_probe (from
                       experiments/08_hil/hil_server.py:267) + a mountable probe_server()
  vendor/fastmcp-docs/v4.2.6/   docs/ (without v2/v3), examples/, MANIFEST.json, LICENSE (Apache-2.0);
                                about 4.3 MB (3.3 MB docs + 0.94 MB examples; docs/snippets kept, it's small)
  vendor/fastmcp-skills/        fastmcp-server/, fastmcp-client-cli/ (byte-identical) + skills-lock.json
  tools/okf/validate.py         copied from D:\git\open-knowledge-format\skills\okf-generate\scripts\ (+ LICENSE.md)
  knowledge/                    OKF v0.3 bundle (below)
  tests/                        ported tests + knowledge, vendor and known-issue tests
    fixtures/docs_tree/         copied from oc_fastmcp
    fixtures/upstream_server.py a server that logs, reports progress and elicits, for stdio pins
```

**Left out, with the reason recorded in the sync skill's source map so later runs don't revisit it:**
- csvtools, the CSV servers and dashboard, gateway composition, `data/`, the statistics and math demo servers: these are demo domain.
- `docs_client`: needs the network.
- The devshot/cdp screenshot scripts: need Chrome, a network fetch on first run, and Windows paths. The technique is kept as a knowledge concept.
- The benchmark: tied to the 84-tool catalog. The method is kept as a concept.
- `experiments/06_skills/read_skills.py` (the MCP skill → local folder bridge): kept as a Pattern concept, not shipped code.
- Labs, plans, backlog, reports and screenshots.
- The sync skill's own folder `.claude/skills/sync-fmcp-builder/**` and this plan file.

The fmcp-docs server answers both the version-matched vendor docs and the knowledge bundle, so a small model needs only one MCP entry with six clearly named tools.

## Knowledge bundle (OKF v0.3)

**Root `knowledge/index.md`**
- Frontmatter: `okf_version: "0.3"`, `title`, `description`.
- Body: sections linking each topic `index.md`.

**`knowledge/log.md`**
- `## 2026-12-01` heading with an `**Import**` entry.

**One concept per file**
- Frontmatter: `type`, `title`, `description` (one sentence, which includes the symptom or exact error text so it can be searched for), `tags` (topic, host, platform). Add `status`/`superseded_by` only when needed.
- One extension key, `x-fmcp-fastmcp: "4.2.6"`, records the version the finding was verified on. A version bump then knows what to re-check.
- No provenance fields.
- No references to the excluded demo code (CSV servers, dashboard, labs): each concept carries its own minimal code snippet.

**Types and their body headings**

| Type | Body headings |
|---|---|
| `Gotcha` | `# Symptom` / `# Cause` / `# Fix` / `# Applies to` |
| `Pattern` | recipe with code |
| `Decision Guide` | "which approach when" tables |
| `Reference` | signatures, host matrix, known gaps |
| `Helper` | how to use one shipped module or CLI |
| `Playbook` | verification, testing, offline install, version bump procedure |

Links between concepts are relative markdown links.

**Topic folders, each with an `index.md`** (about 100–120 concepts, deduplicated using the source map, see "Build order" step 2):
- `protocol/`: protocol eras (the cross-cutting hub), logging deprecated, ping "Method not found", deprecations.
- `cli/`: env vars not forwarded over stdio (a hub that many concepts link to), `run` ignores `__main__`, `:` sources need `--command`, JSON arguments, `--resources` doesn't list templates, `--path` default.
- `tools/`: creation-patterns guide, ToolError vs a plain exception, `$defs` inlined, `from_function` limits, untyped functions mean no output schema, docstring `Args:`, `{"result": x}` wrapping, ToolTransform.
- `composition/`: mount / proxy / ClientGroup guide, a dead upstream is silent, logs don't cross a stdio proxy, proxy mode mirrors the era, namespaces rewrite URIs, renaming and hiding proxied tools, signatures.
- `discovery/`: recommendation guide, BM25 cost and synonym misses, regex anchors, Code Mode sandbox limits (call cap: 4 calls with a cap of 3 fail, per `experiments/05_discovery/code_mode_demo.py:39` and `discovery.md`), the Monty generator-expression gotcha, hidden is not uncallable, session-visibility leak, CodeModeClient.
- `skills/`: serving skills, missing root is silently empty, proxies need `skills=True`, namespaces, era conflict, `providers.skills` removed in 4.3, `mcp-skill-to-local` (Pattern: `read_skill` + `to_directory`, from `experiments/06_skills/read_skills.py`; matters for opencode, which loads local skill folders).
- `apps/`: gotchas A–I, rewritten without the dashboard (A carries a self-contained `_prefab_to_json(app, fastmcp_app_name=...)` snippet; D, F and G lose the CSV wording), dev preview (network on first run, `--no-reload` on Windows, `BROWSER=true`), payload cost, offline renderer (`PREFAB_BUNDLED_RENDERER`, `PREFAB_RENDERER_URL`), CSP, the headless screenshot technique.
- `hil/`: era guard pattern, `ask()`, ConfirmGate, probes P1–P7, FormInput `{}` bug, advisory cards, `guarded-write` (Pattern: fingerprint, stale check, dry run when the client can't elicit, outcome table; from `hil_write.py` and `hil.md`), `decline-vs-cancel` (tied to the outcome table).
- `hosts/`: host matrix (Claude Code evidence, opencode untested), Claude Code notes, **opencode MCP config with stdio and HTTP examples**.
  - stdio: `{"type":"local","command":["uv","run","--directory","<repo>","python","-m","fmcp_builder.servers.docs"],"environment":{"UV_OFFLINE":"1"}}`, plus why to use `python -m` rather than a cwd-relative path. `UV_OFFLINE=1` stops `uv run` trying the network.
  - HTTP: `fmcp-serve up fmcp-docs`, then `{"type":"remote","url":"http://127.0.0.1:8767/mcp","enabled":true,"oauth":false}` (the shape `fmcp-serve config opencode` emits).
  - Skill folder discovery (`.agents/skills/` vs `.opencode/skills/`): marked "to confirm against the installed opencode version".
- `serving/`: HTTP launcher, Windows job-object breakaway, `os.kill(pid, 0)` kills on Windows, readiness via a client connect, no auth on `0.0.0.0`, POSIX untested.
- `testing/`: in-memory Client, parametrising over both eras, known-issue pin tests, timeouts, scripted benchmark method, headless host checks.
- `platform/`: Windows UTF-8 output, MSYS path rewriting, read-only `.git` rmtree, `uv run` job objects.
- `docs-retrieval/`: version mapping, lookup order, offline docs server, never load `llms-full.txt`, docs-on-main drift, finding the installed source portably (`uv run python -c "import fastmcp,os;print(os.path.dirname(fastmcp.__file__))"`; `.venv/Lib/site-packages` is Windows-only).
- `practices/`: uv toolchain rules, definition of done, findings-note template, `okf-conventions`, known gaps (auth, observability, opencode, Linux, elicitation inside background tasks: deferred to Stage 11, no finding yet), offline install playbook, version-bump playbook.
  - Offline install playbook: (a) Python 3.13 must already exist on the target (`uv python install` needs network): copy the uv-managed Python or use a system 3.13; (b) move the wheels by copying a populated `UV_CACHE_DIR` (same OS and arch) or a wheelhouse built from `requirements.txt` with hashes; (c) install with `uv sync --offline` (plus `--find-links <wheelhouse>` for a wheelhouse).
  - Version-bump playbook (built only from steps already done): refetch docs, `git diff -- vendor/fastmcp-docs` in fmcp-builder as the docs diff between tags (replaces the pruned `.git`), re-run pin tests, re-verify `x-fmcp-fastmcp`.
- `helpers/`: one `Helper` concept per shipped module or CLI (including `probes`).

**Inconsistencies settled while reviewing (2026-12-01):**
- App payload size: write "~40 K chars" and quote the measured 39,454 / 41,164 chars as examples.
- Code Mode call cap: **4 calls with a cap of 3** fail (`code_mode_demo.py:39`, `discovery.md:87`). The "5 calls" in `stage_05_discovery_at_scale_plan.md:32` is stale.
- The overturned 08 guess: `stage_08_human_in_the_loop_plan.md:43` says "Claude Code probably uses the handshake era"; line 135 overturns it (Claude Code uses 2026-07-28). Don't migrate the guess.

`fmcp-knowledge index` regenerates the topic `index.md` files from the frontmatter, so they can't drift.

## Tests in fmcp-builder
These are ported from oc_fastmcp, with fixtures copied:
- docs index (17 tests, `tests/fixtures/docs_tree`), docs server (env vars renamed to `FMCP_*`), fetch with FakeGit;
- launcher (temporary registries; round-trip on the smoke server);
- generator: about 16 of the 21 tests (the synthetic `SAMPLE_SOURCE` module, the ToolTransform test, and the `statistics` catalog/value tests via `build_server("statistics", ...)`, since it's stdlib). `test_generated_csv_*`, `test_math_catalog` and the `statistics_generated` server tests stay behind;
- skills helper: the fail-fast, invalid-folder and reload tests with `tmp_path` skill folders; `extra_providers` tested with a small inline `SkillCatalogProvider` (the `csv-analysis` / `DatasetSkillsProvider` tests stay behind);
- HIL gate tests with `ScriptedHandler`, against the smoke server (read-only `echo` passes, `add` is gated);
- `probes` and `apply_discovery` (the modes list only meta-tools; search finds and calls a tool).

New tests:
- `ask()` on both eras. It has no direct tests today.
- knowledge (frontmatter, link resolution, weighted search, index regeneration).
- **The bundle validates:** `tools/okf/validate.py knowledge --strict` exits 0. No broken links, and every concept has a title, description and tags.
- **The vendor snapshot matches the installed version:** `MANIFEST.json` version equals `fastmcp` 4.2.6, and DocsIndex loads more than 300 pages.
- **Vendor skills are byte-identical:** sha256 of each `SKILL.md` equals its `wellKnownDigest` in `skills-lock.json`.
- **Skills stay lean:** every `.agents/skills/*/SKILL.md` has valid frontmatter (name matches the folder, description present), is at most about 60 lines, and every concept id (backticked `topic/slug`), file path or link it mentions resolves. This is the guard against knowledge creeping back into skills.
- `tests/known_issues/`: self-contained versions of the behaviour pins, each against a minimal inline server (stdio pins launch `tests/fixtures/upstream_server.py` with `StdioTransport(sys.executable, [path], env=dict(os.environ))`). Each test docstring links its concept id, so a failure after a version bump points at the knowledge to update. At least:
  - logs dropped by a stdio proxy, progress still crossing (from `test_composition.py`);
  - a dead upstream dropped with a warning (from `test_composition.py`);
  - apps gotcha A, mounted app names, with an inline `FastMCPApp` (from `test_csv_dashboard.py:99`);
  - FormInput submits `{}`, with an inline model (from `test_hil.py:394`);
  - HIL P3, a gate in front of a self-asking tool loops to the round cap;
  - `mcp_types.version.MODERN_PROTOCOL_VERSIONS` still imports (used by `hil/ask.py`).

## Atomic skills in fmcp-builder (`.agents/skills/`)
Each skill holds steps plus pointers: the topic `index.md` it relies on, named concept ids, suggested `search_knowledge` / `search_docs` queries, and the helper modules to use. `AGENTS.md` stays short: toolchain rules, the lookup order, a list of the skills, and the definition of done.

| Skill | Use when | Points to |
|---|---|---|
| `fastmcp-lookup` | answering any FastMCP API or behaviour question offline | lookup-order concept; fmcp-docs tools; `fmcp-knowledge` CLI; installed-source concept; vendor skill refs |
| `fastmcp-build-server` | writing or extending a server (tools, resources, prompts, errors) | `knowledge/tools/`, `protocol/`; vendor `fastmcp-server` ref; the test and run skills |
| `fastmcp-test` | verifying a server | `knowledge/testing/`; in-memory Client and both-era pattern concepts; `known_issues` tests |
| `fastmcp-run-connect` | running stdio or HTTP and connecting opencode | `knowledge/serving/`, `hosts/opencode-*`, `cli/`; `fmcp-serve` helper concept; vendor `fastmcp-client-cli` ref |
| `fastmcp-compose` | mount, proxy or ClientGroup | `knowledge/composition/` |
| `fastmcp-discovery` | large catalogs: search transforms, Code Mode, visibility | `knowledge/discovery/`; `apply_discovery` helper |
| `fastmcp-hil` | elicitation and confirmation gates | `knowledge/hil/`; `hil.ask` / `hil.gate` helpers; `hil_probe` |
| `fastmcp-apps` | Prefab or custom HTML apps | `knowledge/apps/`; `apps_probe` |
| `fastmcp-skills-serving` | serving skills over MCP | `knowledge/skills/`; `build_skills_server` helper |
| `fastmcp-generate-tools` | turning a module's functions into tools | generator helper concept; `tools/creation-patterns` guide |
| `fmcp-record-finding` | adding or updating a finding in the bundle (works in the segregated environment too) | the `practices/okf-conventions` concept (types, headings, the `x-fmcp-fastmcp` key, linking); `fmcp-knowledge index`; `tools/okf/validate.py --strict` |

## Sync skill (in oc_fastmcp): `.claude/skills/sync-fmcp-builder/`
It follows the same skill rules: steps and pointers only. The concept conventions live in fmcp-builder (`practices/okf-conventions`). For OKF syntax it points to `D:\git\open-knowledge-format\skills\okf-generate` (with the provenance override) and runs that repo's `validate.py`.

`tests/test_skills_server.py::test_project_claude_skills_are_valid` loads every `.claude/skills/*` folder through `SkillsDirectoryProvider`, so `SKILL.md` needs valid frontmatter with `name: sync-fmcp-builder`. `ruff check .` also lints `scripts/delta.py`.

**Files:**
- `SKILL.md`: the procedure.
- `source-map.md`: source path → target file(s) or concept ids, plus the transform notes (renamed env vars and imports) and the exclusion list with reasons. It doubles as the migration inventory and duplicate table (see "Build order" step 2).
- `sync-state.toml`: `source_path = "D:/git/testing-fastmcp"`, `last_source_commit`, `target_path = "D:/git/fmcp-builder"`, `okf_version`, `fastmcp_version`.
- `scripts/delta.py`: runs `git diff --name-status <last>..HEAD` and groups the changed files as mapped code / knowledge sources / excluded / **unmapped**. It refuses to run when a non-excluded file is dirty; its own skill folder and this plan file are excluded both from the delta and from the dirty check.

**Procedure:**
1. Run `delta.py`.
2. Port code changes using the map.
3. For each new or changed finding:
   - search the existing concepts and update one rather than duplicate;
   - when a finding is overturned, set `status: deprecated` plus `superseded_by`.
4. Decide about unmapped files and record the decision in the map.
5. On a fastmcp pin bump:
   - refetch the docs with `fetch --dest vendor/... --prune`;
   - bump the pin, re-lock and re-export the requirements;
   - run the known-issue tests and update the `x-fmcp-fastmcp` versions of the concepts that were re-verified.
6. Run `fmcp-knowledge index`, the validator, pytest and ruff.
7. Append to `log.md`, update `sync-state.toml`, and remind the user to commit both repos.

The skill is finished **last** and records what the initial build actually needed. Its first check is a `delta.py` run after the user commits: it shows 0 mapped and 0 unmapped files, with CLAUDE.md listed as a knowledge source (only the pointer line below). The first real sync acknowledges that line and moves `last_source_commit` forward.

Also add a line under the Layout section of oc_fastmcp `CLAUDE.md` pointing to the skill.

## Build order
1. Step 0. Scaffold with `uv init --package --build-backend uv` (or by hand), then `uv add` the pinned deps, `uv lock`, and the exports.
2. Draft `source-map.md` in oc_fastmcp first: every source file → concept ids or target module, with duplicates merged. This is the inventory steps 3–5 work from.
3. Port the code modules and their tests. Fetch the docs with the generalised fetch into `vendor/` with `--prune`, and add the LICENSE.
4. Copy the OKF validator and its LICENSE from the local checkout. No network access is needed for this step.
5. Write the knowledge bundle, topic by topic, from the source map. This includes `practices/okf-conventions` and any knowledge pulled out of the vendor skills that the vendor docs don't cover. Add `knowledge.py`, fold it into the docs server, and regenerate the indexes. Write the known-issue tests alongside.
6. Copy the vendor skills to `vendor/fastmcp-skills/` and index them. Write the 11 atomic skills, `AGENTS.md` and `README.md`.
7. Finish the sync skill in oc_fastmcp (SKILL.md, final source map, `sync-state.toml`, `delta.py`).

## Verification
- In fmcp-builder: `uv sync`, `uv run pytest`, `uv run ruff check .`, and `uv run python tools/okf/validate.py knowledge --strict`.
- **Offline run:** `uv sync --offline` then pytest, which proves the lock resolves from the local cache. Then repeat with an **empty** cache to prove the transfer route works: `UV_CACHE_DIR=<fresh> uv sync --offline --find-links <wheelhouse>` (or with a copied cache). Then:
  - `uv run fastmcp call src/fmcp_builder/servers/docs.py search_knowledge query="elicit Method not found"` returns the protocol-era concept (no env vars reach the server, so this also checks the `__file__` root resolution);
  - `search_docs query="tool transformation"` returns vendor pages;
  - `read_knowledge` shows the Links footer.
- HTTP: `uv run fmcp-serve up fmcp-docs`, then `fastmcp list http://127.0.0.1:8767/mcp --auth none`, `fmcp-serve config opencode`, and `down`.
- `uv run python -m fmcp_builder.generator statistics` previews tools.
- Check that `requirements.txt`, `requirements-dev.txt` and `pylock.toml` regenerate identically from `uv.lock`.
- In oc_fastmcp: oc_fastmcp's own pytest and ruff still pass (including `test_project_claude_skills_are_valid`). After the user commits, `uv run python .claude/skills/sync-fmcp-builder/scripts/delta.py` reports 0 mapped and 0 unmapped files, with only the CLAUDE.md pointer line as a knowledge-source change.
