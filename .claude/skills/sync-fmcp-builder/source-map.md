# Source map: oc_fastmcp → fmcp-builder

The migration inventory. `scripts/delta.py` reads the four tables below (first column: backticked
paths or globs, `*` also matches `/`; the most specific pattern wins) and sorts changed files into
**mapped code**, **knowledge sources**, **excluded** and **unmapped**. Concept ids resolve to
`knowledge/<id>.md` in fmcp-builder. Each concept appears once; this table is also the duplicate
table (a fact repeated in several sources maps to one concept).

## Transforms
| oc_fastmcp | fmcp-builder |
|---|---|
| `oc_fastmcp.lib.docs_index` | `fmcp_builder.docs.index` (`DOCS_URL`, `REPO_BLOB_URL`, `SKIP_DIRS`, nav version → constructor parameters; extra sections for the vendor skills) |
| `oc_fastmcp.scripts.fetch_docs` | `fmcp_builder.docs.fetch` (`--dest`, `--repo`, `--tag-pattern`, `--prune`; `/LICENSE` in the sparse set; version from `importlib.metadata`) |
| `oc_fastmcp.servers.docs_local` (`fastmcp-docs-local`) | `fmcp_builder.servers.docs` (`fmcp-docs`, adds `search_knowledge`, `read_knowledge`, `knowledge://{id*}`) |
| `oc_fastmcp.scripts.serve` (`oc-serve`) | `fmcp_builder.serve.launcher` (`fmcp-serve`, name prefix `fmcp-`) |
| `oc_fastmcp.servers.hello` | `fmcp_builder.servers.smoke` (+ read-only `echo`) |
| `oc_fastmcp.lib.paths.find_repo_root` | `fmcp_builder.paths.find_root` (`FMCP_ROOT`, markers from cwd and `__file__`) |
| `hil_ask` / `hil_gate` / `hil_scripted` (lab imports) | `fmcp_builder.hil.ask` / `.gate` / `.scripted` |
| `OC_FASTMCP_DOCS_DIR` | `FMCP_DOCS_DIR` (+ `FMCP_KNOWLEDGE_DIR`) |
| `OC_FASTMCP_SERVE_REGISTRY`, `OC_FASTMCP_SERVE_STATE` | `FMCP_SERVE_REGISTRY`, `FMCP_SERVE_STATE` |
| `.cache/fastmcp-docs/v<ver>/` | `vendor/fastmcp-docs/v<ver>/` (committed, pruned: no `.git`, `docs/v2`, `docs/v3`) |
| `.claude/skills/fastmcp-*` (active skills) | `vendor/fastmcp-skills/` (reference docs, byte-identical, indexed as section `vendor-skills`) |
| Demo wording (CSV, dashboard, `OC_FASTMCP_DATA_DIR`) | Self-contained snippets in each concept |
| `oc-http-` config prefix | `fmcp-` (not doubled: `fmcp-docs` stays `fmcp-docs`) |
| `tool.annotations.readOnlyHint` (reads, deprecated) | `tool.annotations.read_only_hint` |
| `from conftest import ...` in tests | `tests/support.py`, `tests/known_issues/ki_support.py` (two conftest modules clash) |

## Duplicates merged
Facts repeated across sources, each kept as one concept (the other sources only point at it).

| Fact | Repeated in | Concept |
|---|---|---|
| Env vars don't reach a stdio server | CLAUDE.md, reference README, host_support note 4, composition gotcha 4, skills reload section, hil.md, review 2.2 | `cli/env-vars-not-forwarded` |
| `ctx.elicit` needs the handshake era | CLAUDE.md, host_support notes 7 and 18, composition gotcha 3, stage 04/06 and 08 plans, hil.md, review headline 1 | `protocol/elicit-unavailable-on-modern` |
| `ping` is "Method not found" on 2026-07-28 | CLAUDE.md, serving_http.md, serve.py | `protocol/ping-method-not-found` |
| Launch stdio servers with `python -m` | CLAUDE.md, host_support note 1, docs_local and gateway docstrings, composition | `hosts/stdio-launch-from-any-cwd` |
| App payload ~40 K chars in Claude Code (39,454 / 41,164 measured) | CLAUDE.md, apps.md, host_support note 16, backlog, review 3.7 | `apps/payload-cost` |
| Code Mode call cap: 4 calls with a cap of 3 fail | discovery.md:87, code_mode_demo.py:39 (the "5 calls" in stage_05 plan:32 is stale) | `discovery/code-mode-sandbox-limits` |
| Claude Code's elicitation era | stage_08 plan:43 guessed handshake; :135 and hil.md overturn it (2026-07-28). The guess is not migrated | `hosts/claude-code-notes` |
| MCP logging deprecated | reference README, host_support note 3, stage 02 plan, backlog, review | `protocol/logging-deprecated` |
| Missing skills root is silently empty | skills_over_mcp gotcha 1, stage 04/06 plan, skills_server docstring | `skills/missing-root-silently-empty` |
| Generator expressions are lists in Monty | discovery gotcha 7, host_support note 14, stage 05 plan | `discovery/monty-generator-expressions` |
| Stock FormInput submits `{}` | hil.md gotcha D, host_support note 21, stage 08 plan, backlog | `hil/forminput-submits-empty` |
| Hidden tools stay callable | discovery gotcha 1, host_support note 11, stage 05 plan, gateway docstring | `discovery/hidden-not-uncallable` |
| `--no-reload` for `fastmcp dev apps` on Windows | CLAUDE.md, apps.md, stage 07 plan | `apps/dev-preview` |
| Windows UTF-8 output | CLAUDE.md, reference README, review 2 | `platform/windows-utf8-output` |

## Code
| Source | Target | Notes |
|---|---|---|
| `pyproject.toml` | `pyproject.toml` | Only the `fastmcp` pin and shared deps (psutil, pyyaml, dev group). Re-lock and re-export after a change |
| `uv.lock` | `uv.lock`, `requirements*.txt`, `pylock.toml` | Never copied: re-lock in fmcp-builder |
| `.python-version` | `.python-version` | |
| `src/oc_fastmcp/lib/paths.py` | `src/fmcp_builder/paths.py` | |
| `src/oc_fastmcp/lib/docs_index.py` | `src/fmcp_builder/docs/index.py` | |
| `src/oc_fastmcp/scripts/fetch_docs.py` | `src/fmcp_builder/docs/fetch.py` | |
| `src/oc_fastmcp/servers/docs_local.py` | `src/fmcp_builder/servers/docs.py` | |
| `src/oc_fastmcp/servers/hello.py` | `src/fmcp_builder/servers/smoke.py` | |
| `src/oc_fastmcp/scripts/serve.py` | `src/fmcp_builder/serve/launcher.py` | |
| `serve.toml` | `serve.toml` | Different entries (fmcp-docs 8767, smoke 8765); port registry-format changes only |
| `serve.ps1`, `serve.sh` | `serve.ps1`, `serve.sh` | |
| `src/oc_fastmcp/generator/*` | `src/fmcp_builder/generator/*` | Imports renamed |
| `src/oc_fastmcp/servers/skills_server.py` | `src/fmcp_builder/skills.py` | `build_skills_server` only; the CSV skill and `DatasetSkillsProvider` stay behind |
| `src/oc_fastmcp/servers/gateway.py` | `src/fmcp_builder/discovery.py` | `apply_discovery` only; the gateway is demo composition |
| `src/oc_fastmcp/servers/statistics_generated.py` | `tests/test_generator.py` | Its `ModuleProvider` config, inline in the statistics tests |
| `experiments/08_hil/hil_ask.py` | `src/fmcp_builder/hil/ask.py` | |
| `experiments/08_hil/hil_gate.py` | `src/fmcp_builder/hil/gate.py` | Without the demo server and the `sys.path` insert |
| `experiments/08_hil/hil_scripted.py` | `src/fmcp_builder/hil/scripted.py` | |
| `experiments/07_apps/host_check.py` | `src/fmcp_builder/probes.py` | `apps_probe` only; the host-check script stays behind |
| `.claude/skills/fastmcp-server/SKILL.md`, `.claude/skills/fastmcp-client-cli/SKILL.md`, `skills-lock.json` | `vendor/fastmcp-skills/` | Byte-identical; `tests/test_vendor.py` checks `wellKnownDigest` |

## Tests
| Source | Target | Notes |
|---|---|---|
| `tests/fixtures/docs_tree/*` | `tests/fixtures/docs_tree/*` | Copied as is |
| `tests/test_docs_index.py` | `tests/test_docs_index.py` | |
| `tests/test_docs_local.py` | `tests/test_docs_server.py` | `FMCP_*` env vars; knowledge tools added |
| `tests/test_fetch_docs.py` | `tests/test_fetch.py` | FakeGit; `--dest`, `--prune`, LICENSE |
| `tests/test_serve.py` | `tests/test_launcher.py` | Temporary registries; round trip on the smoke server |
| `tests/test_hello.py` | `tests/test_smoke.py` | |
| `tests/test_generator.py` | `tests/test_generator.py` | Not the `csv_*` parity tests or `test_math_catalog` |
| `tests/test_skills_server.py` | `tests/test_skills.py` | `tmp_path` skill folders; inline `SkillCatalogProvider` for `extra_providers` |
| `tests/test_gateway.py` | `tests/test_discovery.py` | The discovery-mode tests only, on the smoke server |
| `tests/experiments/test_hil.py` | `tests/test_hil.py`, `tests/known_issues/test_hil_pins.py` | Gate tests on the smoke server; FormInput and P3 pins |
| `tests/test_composition.py` | `tests/known_issues/test_composition_pins.py` | stdio pins launch `tests/fixtures/upstream_server.py` |
| `tests/test_csv_dashboard.py` | `tests/known_issues/test_apps_pins.py` | Gotcha A with an inline `FastMCPApp` |
| `tests/experiments/test_discovery.py` | `tests/known_issues/test_discovery_pins.py` | Sandbox, regex and visibility pins on an inline server |

## Knowledge sources
| Source | Concepts |
|---|---|
| `CLAUDE.md` | `practices/uv-toolchain`, `practices/definition-of-done`, `docs-retrieval/version-mapping`, `docs-retrieval/lookup-order`, `docs-retrieval/never-load-llms-full`, `cli/*`, `platform/windows-utf8-output`, `hosts/stdio-launch-from-any-cwd`, `serving/readiness-client-connect`, `apps/dev-preview` |
| `docs/reference/README.md` | `docs-retrieval/version-mapping`, `docs-retrieval/docs-on-main-drift`, `protocol/logging-deprecated`, `protocol/deprecations`, `tools/defs-inlined`, `tools/tool-error-vs-exception`, `cli/json-arguments`, `cli/resources-flag-no-templates`, `cli/run-ignores-main`, `platform/msys-path-rewriting`, `platform/windows-utf8-output` |
| `docs/reference/host_support.md` | `hosts/host-matrix`, `hosts/claude-code-notes`, `hosts/stdio-launch-from-any-cwd`, `cli/env-vars-not-forwarded` |
| `docs/reference/serving_http.md` | `serving/*`, `platform/uv-run-job-objects`, `helpers/fmcp-serve`, `hosts/opencode-mcp-config` |
| `docs/reference/creation_patterns.md` | `tools/creation-patterns`, `tools/from-function-limits`, `tools/untyped-no-output-schema`, `tools/tool-transform`, `helpers/generator` |
| `docs/reference/composition_proxy.md` | `composition/*`, `cli/colon-source-needs-command` |
| `docs/reference/discovery.md` | `discovery/*`, `testing/scripted-benchmark` |
| `docs/reference/skills_over_mcp.md` | `skills/*` |
| `docs/reference/apps.md` | `apps/*`, `testing/headless-host-checks` |
| `docs/reference/hil.md` | `hil/*`, `cli/call-answers-elicitation`, `helpers/hil-ask`, `helpers/hil-gate`, `helpers/hil-scripted` |
| `docs/reports/2026-11-28_phase2_review.md` | Decision guides: `docs-retrieval/retrieval-methods`, `practices/guidance-delivery`, `tools/resources-vs-tools`, `tools/creation-patterns`, `tools/workflow-vs-single-tools`, `composition/mount-proxy-clientgroup`, `discovery/choose-discovery-mode`, `apps/when-to-use-apps`, `hil/choose-hil-method`, `testing/verification-methods`; gaps: `practices/known-gaps` |
| `docs/plans/phase2/skeleton.md` | `practices/findings-note-template`, `practices/definition-of-done` |
| `docs/plans/phase2/stage_*_plan.md` | The findings and results sections, by stage: 01 `docs-retrieval/*`, `platform/*`; 02 `tools/bounded-results`, `protocol/*`; 03 `tools/*`; 04/06 `composition/*`, `skills/*`; 05 `discovery/*`; 07 `apps/*`; 08 `hil/*`. Stage 09+ plans: new `hosts/` rows and opencode findings |
| `docs/plans/phase2_backlog.md` | `practices/known-gaps`, `practices/upstream-bug-candidates` |
| `experiments/*/README.md` | The topic of the lab (04 `composition/`, 05 `discovery/`, 06 `skills/`, 07 `apps/`, 08 `hil/`) |
| `experiments/06_skills/read_skills.py` | `skills/mcp-skill-to-local`. Code not shipped: kept as a Pattern concept |
| `experiments/08_hil/hil_server.py` | `hil/guarded-write`, `helpers/probes` (`hil_probe`, ported into `probes.py`) |
| `experiments/08_hil/hil_write.py` | `hil/guarded-write`, `hil/decline-vs-cancel` |
| `experiments/08_hil/hil_apps.py` | `hil/enforced-app-card`, `hil/advisory-cards`, `hil/forminput-submits-empty` |
| `experiments/08_hil/probe_*.py` | `hil/probe-results` |
| `experiments/05_discovery/code_mode_demo.py` | `discovery/code-mode-sandbox-limits` (call cap: 4 calls with a cap of 3 fail, line 39) |
| `experiments/05_discovery/benchmark.py` | `testing/scripted-benchmark`, `discovery/choose-discovery-mode`. Code not shipped: tied to the 84-tool catalog |
| `experiments/05_discovery/visibility_server.py` | `discovery/visibility-by-tag`, `discovery/session-visibility-leak` |
| `experiments/07_apps/screenshot/*` | `apps/headless-screenshot`. Code not shipped: needs Chrome, a network fetch on first run and Windows paths |
| `src/oc_fastmcp/servers/csv_dashboard.py` | `apps/prefab-app-loses-app-name`, `apps/null-group-labels`, `apps/datatable-columns-static` |

## Excluded
| Source | Reason |
|---|---|
| `.claude/skills/sync-fmcp-builder/*` | This skill (excluded from the delta and the dirty check) |
| `docs/plans/fmcp_builder_plan.md` | The build plan (excluded from the delta and the dirty check) |
| `.gitattributes`, `.gitignore`, `README.md`, `.mcp.json` | oc_fastmcp's own repo files and Claude Code config; fmcp-builder has its own |
| `phase1_planning_prompt.md`, `docs/plans/original_idea_document.md`, `docs/plans/phase1_plan.md`, `docs/plans/phase2/outcomes.md` | Project history |
| `docs/plans/phase2/stage_*.md` | Stage primers (questions, not findings); the `_plan.md` files are knowledge sources |
| `docs/reports/phase2_review.html` | Visual copy of the review |
| `docs/reference/images/*` | Screenshots |
| `docs/reference/llms.txt` | Index of the online docs (tracks `main`); fmcp-builder serves the version-matched snapshot |
| `data/*`, `src/oc_fastmcp/lib/csvtools.py`, `src/oc_fastmcp/scripts/make_sample_data.py` | CSV demo domain |
| `src/oc_fastmcp/servers/csv_server.py`, `src/oc_fastmcp/servers/csv_generated.py`, `src/oc_fastmcp/servers/math_generated.py` | Demo servers (CSV, math) |
| `src/oc_fastmcp/skills_served/*` | Demo skill (`csv-analysis`) |
| `src/oc_fastmcp/clients/*` | `csv_client` is demo; `docs_client` needs the network |
| `src/oc_fastmcp/__init__.py`, `src/oc_fastmcp/lib/__init__.py`, `src/oc_fastmcp/scripts/__init__.py`, `src/oc_fastmcp/servers/__init__.py`, `experiments/.gitkeep` | Package stubs |
| `tests/conftest.py`, `tests/test_csv_server.py`, `tests/test_csvtools.py`, `tests/test_sample_data.py`, `tests/experiments/conftest.py`, `tests/experiments/test_apps.py` | Tests of the demo domain and labs |
| `experiments/*` | Lab code: findings live in `docs/reference/`; the mapped lab files are listed above |
