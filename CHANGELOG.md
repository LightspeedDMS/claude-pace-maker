# Changelog

## [2.39.3]

### Changed
- **Stop-hook validator no longer demands a fixed number of E2E evidence rows (#194).** The prompt asked for "Minimum 3 rows per acceptance criterion" (FORMAT B / OPTION 2a) and "Minimum 3 rows covering the key behaviours" (FORMAT C / OPTION 2b), which pushed agents to invent scenarios to fill rows. Evidence is now driven by what is being proven: FORMAT B / OPTION 2a need at least one row per acceptance criterion plus a row for each distinct behaviour or failure mode the criterion requires; FORMAT C / OPTION 2b need a row for each key behaviour the change affects. No fixed count; a criterion or changed behaviour with no row is still missing evidence and blocks. FORMAT A, the exits and the column validation rules are unchanged. (`src/pacemaker/prompts/stop/stop_hook_validator_prompt.md`, locked by `tests/test_stop_hook_prompt_async_wait.py`, `docs/dev/reviewer-pipeline.md`)

## [2.39.2]

### Fixed
- **`pace-maker status` no longer leaves `-wal`/`-shm` files in a flagged shared dir (#190).** `_get_latest_usage` opened the shared `usage.db` with a plain `sqlite3.connect` before any directory check, so on a dir flagged by the #189 check (sticky bit + `fs.protected_regular>=2`) it still created caller-owned side files while reporting the problem. It now runs `validate_shared_data_dir()` first for a shared path and skips the DB, like it already did for refused symlinks. Audit of every other read path `status` / `sessions` use: the usage-model reads, blockage stats and secrets metrics go through `execute_with_retry` / `_open_connection`, and the registry load goes through `get_connection`, all of which validate before connecting; the write probe only opens an existing file (nothing to create). Default installs are unchanged.
- **The test suite no longer touches the real `~/.claude-pace-maker` (#188).** Closed by the v2.39.1 `tests/conftest.py` change (HOME points at a throwaway dir before pacemaker is first imported). Verified with a full run under `bwrap` with a brand-new empty HOME and an empty directory mounted over the real `~/.claude-pace-maker`: both stayed empty. One remaining way to resolve the passwd home was closed (a test subprocess with an env that had no `HOME`), and a permanent guard was added: `tests/conftest.py` records whether the real `~/.claude-pace-maker` exists before the suite starts and fails the run, naming the files, if the suite created it (`tests/real_home_guard_support.py`, `tests/test_real_home_guard_188.py`). It never judges a machine with a live install (its own hooks write there).

## [2.39.1]

### Fixed
- **Shared data dir: the README's sticky bit (mode 3770) made every shared write fail on Ubuntu (#189).** With `fs.protected_regular=2` (Ubuntu's default) the kernel refuses `open(O_CREAT)` on another user's file in a sticky, group-writable directory; SQLite then silently goes read-only ("attempt to write a readonly database") for both users while hooks still exit 0. The recommended mode is now **2770** (setgid, no sticky bit). pace-maker now detects the combination loudly: `pace-maker status` and every shared DB open report `shared_data_dir '<dir>' has the sticky bit and fs.protected_regular=N ... Use mode 2770 (chmod o-t ...)` (world-writable sticky dirs from level 1, group-writable from level 2; an unreadable sysctl reports nothing). `status` also names any shared DB that is writable but cannot be opened with `O_CREAT`. Nothing is read from `/proc` and nothing changes for installs without `shared_data_dir`. The README security text no longer relies on the sticky bit and states the residual symlink-swap race honestly. (`src/pacemaker/data_dir.py`, `docs/dev/shared-data-dir.md`)
- **Test suite no longer touches the real `~/.claude-pace-maker` (likely fixes #188).** `tests/conftest.py` now sets HOME to a throwaway directory before pacemaker is first imported. Import-time constants such as `DEFAULT_STATE_PATH` and `DEFAULT_DB_PATH` used to be frozen from the real home, so hook-state tests wrote `state.json` and a 0600 `state.json.lock` there, and with `shared_data_dir` set they could resolve to the real shared database (`tests/test_import_time_home_isolation_189.py`). #188 stays open until a run as a user without `~/.claude-pace-maker` confirms nothing appears.

## [2.39.0]

### Added
- **Optional shared data directory so several OS users report into one `usage.db` / `session_registry.db` (#187).** Opt-in via `"shared_data_dir": "/var/lib/claude-pace-maker"` in the per-user `~/.claude-pace-maker/config.json`. **With the setting absent (or null) nothing changes**: same paths, same file modes, secrets stay in `usage.db`. In shared mode only the two monitoring SQLite DBs move; code, config, rules, state, logs, `version_status.db`, `intent_declarations.db` and the `secrets` table stay per user (`secrets.db`, 0600; existing per-user secrets are copied over once). Shared DBs are created 0660 (O_EXCL, race-safe) and umask 007 is held only while a connection is opened, which fixes the "attempt to write a readonly database" race between two users with umask 022. A configured-but-missing/unwritable dir fails loudly and shows in `pace-maker status`; there is no fallback. (`src/pacemaker/data_dir.py` is the single resolver; see README "Shared data directory" and `docs/dev/shared-data-dir.md`.)
- **Rows record the writing OS user.** Nullable `os_user` column on `usage_snapshots`, `pacing_decisions`, `blockage_events`, `activity_events`, `governance_events`, `accumulated_costs` (`usage.db`: `SCHEMA_VERSION` 2, column declared last in `SCHEMA` and appended to version-1 DBs by an idempotent migration) and `sessions`, `agents` (`session_registry.db`). Additive, idempotent, safe under concurrent open; old rows keep NULL and old readers (claude-usage) are unaffected. Rows from the shared registry are treated as untrusted (own-user and UUID filter, type-checked pid/timestamps, control characters stripped before reaching Claude or the terminal). Symlinks or special files planted in the shared dir for a DB or its side files are refused, never followed (README recommends the sticky bit, mode 3770). A malformed `shared_data_dir` never breaks imports: DB opens fail and are logged, status shows `INVALID`. In shared mode `pace-maker status` lists every user's live sessions and `pace-maker sessions` gains an `OS_USER` column.

## [2.38.2]

### Fixed
- **Old-snapshot cleanup no longer fails with `no such column: id` on databases from older versions (#179).** `_delete_old_rows_in_batches()` now batches its DELETE by SQLite's implicit `rowid` instead of `id`. `usage_snapshots` tables created by older pace-maker versions have no `id` column (`CREATE TABLE IF NOT EXISTS` never adds it), so every hook logged the error and old snapshots were never deleted. On tables declared `id INTEGER PRIMARY KEY`, `rowid` is an alias of `id`, so behavior there is unchanged. No schema change, no migration, `SCHEMA_VERSION` untouched (the claude-usage monitor reads this DB). (`src/pacemaker/database.py`)

## [2.38.1]

### Fixed
- **macOS: pace-maker no longer paces against a stale account after a Claude login switch (#177).** On Darwin `load_access_token()` reads the Keychain item `Claude Code-credentials` first (3 s subprocess timeout) and uses `~/.claude/.credentials.json` only when the Keychain read fails, logging a warning. A Keychain payload without a `claudeAiOauth` object or a non-empty string `accessToken` is rejected with a specific warning and also falls back to the file. Linux is unchanged. Every caller gets this, including `get_user_email` (the Langfuse user-id fallback, via `telemetry/jsonl_parser.py`). (`src/pacemaker/api_client.py`)
- **The cached profile follows the active account.** `profile_cache.json` now carries a top-level `token_fingerprint` (first `TOKEN_FINGERPRINT_LENGTH` = 16 hex chars of sha256 of the access token), and the profile is refetched when the cache is older than the new `profile_cache_max_age_seconds` config (default 3600) or the fingerprint differs or is missing. The cache file is parsed once per refresh, and an invalid timestamp counts as stale. `UsageModel._detect_tier` ignores a cached profile whose fingerprint differs from the current token's (missing key or no token: accepted), matching claude-usage. (`src/pacemaker/profile_cache.py`, `pacing_engine.py`, `constants.py`, `hook.py`, `usage_model.py`)
- **Tier detection uses `organization.rate_limit_tier`** (`default_claude_max_20x` -> 20x, `default_claude_max_5x` -> 5x); `account.has_claude_max` is consulted only when the tier is absent. (`src/pacemaker/fallback.py`)
- **Removed the dead SQLite `profile_cache` read** from `UsageModel._detect_tier`; nothing wrote that table. `database.py` SCHEMA is unchanged. (`src/pacemaker/usage_model.py`)

## [2.32.1] - 2026-06-18

### Added
- **CHECK 3: Clear Bug Detection in Stage 2 code review.** The LLM-based validation stage now screens proposed code for seven unambiguous bug classes: silent failure (ignored return value), off-by-one (loop bounds/slice indices), wrong boolean logic (inverted guard), resource leak (open without close/defer), unbounded loop (no termination condition), unreachable/dead code (return/panic before subsequent lines), and nil/null deref (no nil check after nullable call). Bugs produce a new `CLASSIFICATION: BUG` response, which maps to the new `intent_validation_bug` blockage category and `BG` activity event type, keeping bug blocks separate from clean-code blocks in telemetry. (`src/pacemaker/prompts/pre_tool_use/stage2_code_review.md`, `intent_validator.py`, `constants.py`, `hook.py`)

## [2.32.0] - 2026-06-18

### Added
- **Antigravity CLI (agy) inference provider.** `agy` and ten model aliases (`agy-flash`, `agy-flash-low`, `agy-flash-medium`, `agy-flash-high`, `agy-pro`, `agy-pro-low`, `agy-pro-high`, `agy-gpt-oss`, `agy-sonnet`, `agy-opus`) are now supported as `hook_model` values. Bare `agy` invokes the CLI without `--model`; named aliases pass the corresponding display name via `--model`. All standard failure modes (timeout, not found, non-zero exit, empty stdout) raise `ProviderError` and fall through to the Anthropic SDK fallback. (`src/pacemaker/inference/agy_provider.py`, `model_aliases.py`, `registry.py`, `user_commands.py`) (Story #72)

## [2.31.2] - 2026-06-10

### Fixed
- **Stage-1 TDD regex now accepts the exact format its own rejection feedback prescribes.** `_has_tdd_declaration()` accepts `TEST FILE:` / `TEST SCOPE:` (with a same-line body) alongside the legacy `Test coverage:` / `test:` / `covered by` / `user permission to skip TDD` forms. Previously the NO_TDD feedback instructed a format the regex rejected, so following the instructions verbatim still blocked. (`src/pacemaker/intent_validator.py`)
- **Version-bump detection robust to backticked/underscored forms.** `_is_version_bump()` now recognizes `` bump `__version__` from "X.Y.Z" to "X.Y.Z" `` and semver literals near a bump verb, without over-matching casual "version" mentions. (`src/pacemaker/intent_validator.py`)
- **Same-turn INTENT extraction anchored on the Write/Edit tool_use's requestId group.** New `get_current_turn_message_for_validation()` captures a fragmented same-turn INTENT/skip declaration reliably, with two gates: a prose-only intent-marker gate (markers inside written file content never qualify) and a staleness/pre-flush gate (defers to the n-back path when the anchor belongs to a prior turn or the current tool_use is not yet flushed). INTENT in the immediately-preceding message keeps working. (`src/pacemaker/transcript_reader.py`, `intent_validator.py`, `hook.py`)
- **Stage-1 rejections now log at WARNING** (verdict + file + 200-char message prefix) so false-reject reports are diagnosable from the standard log; previously the diagnostic trail was DEBUG-only and suppressed by the default log level. (`src/pacemaker/intent_validator.py`)
- **pyproject.toml version synced** (was stale at 2.29.2 since 2.31.x; `test_plugin_json_version_matches_pyproject` passes again).

### Added
- **Real-transcript replay regression suite.** 34 fixture cases harvested from ~2,600 actual Claude Code transcripts (30 distinct real Write/Edit calls incl. pre-flush variants and must-block adversarial cases), each reconstructing the transcript exactly as the pre-tool hook saw it, with per-case provenance, historical outcome, and adjudication notes. Corpus-quality guards prevent pruning the net. This suite caught a real over-anchoring regression in an earlier draft of the requestId fix before it shipped. (`tests/test_real_transcript_replay.py`, `tests/fixtures/real_transcript_replay/`)

## [2.31.1] - 2026-06-10

### Fixed
- **APPROVED/BLOCKED verdict now found anywhere in reviewer response.** LLM reviewers (especially Fable) prepend `§` intel/sentiment lines and append narrative explanations after their verdict. `_strip_llm_noise()` strips all `§` lines, and `_find_verdict()` searches for APPROVED/BLOCKED as standalone lines anywhere in the cleaned response. BLOCKED takes priority when both appear. Previously the exact first-line match caused false rejections. (`src/pacemaker/intent_validator.py`)
- **JSONL entries grouped by `requestId` in transcript reader.** Claude Code emits each content block (thinking, text, tool_use) as a separate JSONL entry sharing the same `requestId`. The transcript reader now combines entries with the same `requestId` into a single logical message, so intent text and tool_use from the same turn are seen together by validation. (`src/pacemaker/transcript_reader.py`)
- **Intent extraction supports both grouped and ungrouped JSONL formats.** `extract_current_assistant_message` checks 1 message back for ungrouped (legacy/no requestId) JSONL where intent text and tool_use are separate entries. When `messages[-1]` already contains intent (grouped format), no backward merge is performed. Never searches beyond `messages[-2]` to avoid picking up stale intent declarations from previous turns. (`src/pacemaker/intent_validator.py`)

## [2.31.0] - 2026-06-09

### Added
- **Fable (Claude Fable 5) model support.** `fable` is now a recognized Anthropic model throughout the inference stack — `KNOWN_MODELS`, `AnthropicProvider` aliases, competitive pipeline `_ANTHROPIC_MODELS`, registry routing, and CLI commands (`pace-maker hook-model fable`, `pace-maker prefer-model fable`). Fallback on usage limits is opus. (`src/pacemaker/inference/model_aliases.py`, `anthropic_provider.py`, `competitive.py`, `registry.py`, `user_commands.py`)
- **install.sh auto-upgrades claude-agent-sdk** on every run for global (non-plugin) installs. Previously the SDK was only installed if missing; now existing installs are upgraded to the latest version. (`install.sh`)

### Changed
- **claude-agent-sdk pinned to 0.2.95** (was 0.2.87). Required for Fable model support via the Claude Agent SDK. Plugin venv installs automatically rebuild on next SessionStart due to requirements.txt signature change. (`requirements.txt`)

## [2.30.1] - 2026-06-05

### Changed
- **Competitive synthesis now attributes BLOCKED concerns to the reviewer label(s) that raised them.** When the synthesizer consolidates verdicts, each concern is prefixed with the reviewer label(s) (e.g. `[codex-gpt5]: concern`). If multiple reviewers flag the same concern it is merged into one bullet with combined labels (e.g. `[codex-gpt5, anthropic-sdk]: concern`). Previously all blocking reasons were combined into a plain de-duplicated list with no attribution. (`src/pacemaker/inference/competitive.py`)

## [2.30.0] - 2026-06-04

### Changed
- **Hook-model short aliases now resolve to the latest model in each family.** `opus`/`sonnet`/`haiku` are passed through to the Claude Agent SDK unchanged instead of being converted to pinned model IDs, so intent-validation and code-review calls always use the newest model per family. Previously `opus` → `claude-opus-4-5` and `sonnet` → `claude-sonnet-4-5` (stale pins); now the SDK resolves each family. Explicit `claude-*` IDs still pass through unchanged. (`src/pacemaker/inference/anthropic_provider.py`)
- **All Anthropic SDK reviewer/validator calls now run at `effort="high"`** (Claude Agent SDK thinking-depth control), applied to both the primary and the usage-limit fallback call. (`src/pacemaker/inference/anthropic_provider.py`)

### Removed
- **Deleted dead legacy async SDK helpers** that carried the same stale pinned model IDs and had zero production callers: `_fresh_sdk_call`, `call_sdk_validation_async`, `_call_sdk_intent_validation_async`, `_call_unified_validation_async` (`intent_validator.py`) and `_call_sdk_review_async` (`code_reviewer.py`). All live paths route through `resolve_and_call*` → registry → provider.

### Fixed
- **Unit tests no longer make real external CLI calls.** Some tests invoked the real `codex` CLI — synchronously, and (sneakier) inside `ThreadPoolExecutor` reviewer threads, where a leaked real call made the process hang ~30s at interpreter exit (invisible to pytest's own timer, which reported the file as fast while wall-clock was ~6x longer). Corrected the mock targets to patch the namespace the code imports from (`pacemaker.inference.*`, not the `...registry` submodule) and added an autouse guard in `tests/conftest.py` that fails fast on any real `codex`/`gemini`/`claude` call in a non-e2e test. The `effort`-level tests were rewritten to stub `claude_agent_sdk` via `sys.modules` so they run under interpreters without the SDK installed.

### Docs
- Recorded the project's end-to-end testing philosophy in `CLAUDE.md`: no scripted/automated E2E tests — "end-to-end" means Claude itself executing and inspecting pace-maker when finishing agentic work. Removed two stop-hook prompt tests (`test_stop_hook_prompt_requires_e2e_declaration_for_story_epic`, `test_stop_hook_prompt_excludes_coded_tests_as_e2e_evidence`) that enforced scripted-E2E evidence, to match this philosophy.

## [2.29.1] - 2026-05-29

### Fixed
- **`pace-maker` CLI no longer corrupts its own `~/.local/bin/pace-maker` symlink when invoked from another plugin's hook context** — When a sibling plugin's hook (e.g. the developer plugin's SessionStart wiring) ran the `pace-maker` CLI as a smoke test or via `pace-maker langfuse provision-url ...`, the invocation inherited `CLAUDE_PLUGIN_ROOT` pointing at the *caller's* plugin directory. `_bootstrap_resolve_plugin_root` blindly trusted that value, so `bootstrap_light` rewrote `~/.local/bin/pace-maker` → `<foreign-plugin>/scripts/pace-maker` — a broken symlink (the foreign plugin has no `scripts/pace-maker`). Two-layer defense:
  - `scripts/pace-maker` — pins `PLUGIN_ROOT` to the resolved CLI script dir's parent *before* sourcing `bootstrap-plugin.sh`, so an inherited foreign `CLAUDE_PLUGIN_ROOT` is never consulted on the CLI path.
  - `scripts/bootstrap-plugin.sh` (`_bootstrap_resolve_plugin_root`) and `scripts/doctor.sh` (`find_plugin_root`) — only honor `CLAUDE_PLUGIN_ROOT` when it actually points at a claude-pace-maker plugin root (contains `scripts/bootstrap-plugin.sh`); otherwise fall back to the script-location derivation. A legitimate `CLAUDE_PLUGIN_ROOT` (the real pace-maker hook path) is still honored.

### Tests (`tests/test_pace_maker_cli_foreign_plugin_root.py`)
- `test_status_does_not_rewrite_symlink_to_foreign_plugin` — seeds a real `~/.local/bin/pace-maker` symlink, invokes the CLI through it with `CLAUDE_PLUGIN_ROOT` pointing at a foreign plugin dir, and asserts the symlink target survives unchanged and still resolves to an existing file.
- `test_foreign_claude_plugin_root_is_rejected` — `_bootstrap_resolve_plugin_root` falls back to script-location derivation when `CLAUDE_PLUGIN_ROOT` lacks `scripts/bootstrap-plugin.sh`.
- `test_valid_claude_plugin_root_is_still_accepted` — negative regression: a legitimate `CLAUDE_PLUGIN_ROOT` (real plugin root) is still honored, confirming env-based override was not disabled wholesale.

## [2.29.0] - 2026-05-27

### Changed
- **Managed Python venv with pinned `requirements.txt`** — Bootstrap no longer runs `pip install --user` against the system interpreter (which fails on macOS Homebrew and other PEP 668 environments). Pinned dependencies live in `requirements.txt` at the repo root (single source of truth, consumable by `pip install -r`, dependency scanners, dependabot, and GitHub's dependency graph). They are installed into `~/.claude-pace-maker/venv` via `pip install -r requirements.txt` — idempotent (no-op when satisfied, installs missing, replaces drifted). Hooks and the `pace-maker` CLI use that venv via `resolve_runtime_python()`. `_deps_imports_ok` asserts every spec from `requirements.txt` is installed at its exact pinned version on every runtime resolution, so a drifting venv (manual upgrade, partial install) is detected and repaired on the next `bootstrap_full`.
  - `requirements.txt` — `requests==2.34.2`, `pyyaml==6.0.3`, `claude-agent-sdk==0.2.87`. Shipped in the plugin cache (full repo clone) and the pipx wheel (via `MANIFEST.in`). Bumping a pin or editing the file in any way rolls its sha256, which is the suffix of `.venv_stamp` — `bootstrap_needs_full` detects the mismatch on the next hook and re-installs automatically.
  - `scripts/bootstrap-plugin.sh` — `_ensure_pinned_deps_loaded()` lazily parses `requirements.txt` into a `PINNED_PACKAGES` bash array and computes `DEPS_SIGNATURE` as `sha256(requirements.txt)` (using `sha256sum`/`shasum`/`openssl` — whichever the host has). `_ensure_venv_and_deps()` has a fast path (no lock when the venv is already healthy) and a slow path (`_create_or_repair_venv_locked()` under the install lock) that owns every venv mutation (`rm -rf`, `python -m venv`, `pip install -r`). Portable install lock: `flock` on Linux, `symlink(2)`-based lock at `.venv.lock.link` elsewhere — `ln -s "$$" $VENV_LOCK_LINK` binds the holder's pid into the link target in one atomic syscall, so the lock identity and the holder identity are bound into a single observable name; `readlink` + `kill -0` detects stale holders.
  - `scripts/pace-maker` — bash wrapper that follows `~/.local/bin/pace-maker` through symlinks back to the plugin `scripts/` directory (with `install_source` fallback) before sourcing `bootstrap-plugin.sh`. Uses `_bootstrap_pythonpath` for `PYTHONPATH` setup so the install_source / pipx / `PLUGIN_ROOT` branching lives in one place.
  - `scripts/hook.sh` — prefers the managed venv over system Python via `resolve_hook_python()`. When the venv is unavailable (missing or deps not importable at the pinned versions), the fallback to system Python is logged loudly to `hook_debug.log` (named interpreter, reason, `pace-maker doctor` pointer); throttled to once per hour via `.python_fallback_warn` and cleared on successful `bootstrap_full` so a future regression re-warns.
  - `MANIFEST.in` — ships `requirements.txt` in the pipx-built sdist/wheel.
- **Cheap `bootstrap_needs_full` for per-hook calls** — Replaces the per-hook deep import check (3-module python fork) with a stat + single sha256 of `requirements.txt` (no python fork): `BOOTSTRAP_OK_MARKER` exists, `VENV_PYTHON` is executable, and `.venv_stamp` suffix equals the file's sha256. The deep import + exact-version-pin check still runs on `session_start` via `bootstrap_full` → `_ensure_venv_and_deps`.

### Tests (`tests/test_bootstrap_plugin.py`, `tests/test_plugin_lazy_init.py`)
- `TestBootstrapVenv` — venv created with the pinned interpreter; second `--full` is idempotent; `.venv_stamp` records base python and the sha256 of `requirements.txt`; manually downgrading a dep (`pip install requests==2.32.0`) makes `resolve_runtime_python` reject the venv and the next `bootstrap_full` repairs it; editing `requirements.txt` (simulated by writing a wrong-sha stamp) makes `bootstrap_needs_full` report "needs full"
- `TestConcurrentBootstrap` — 4 parallel `--full` bootstraps don't corrupt the venv (verifies all mutations are serialized inside `_with_venv_install_lock`)
- `TestStaleVenvLockRecovery` — a symlink lock whose target pid is dead is auto-cleared on the next bootstrap (no 30s pip wait, no manual cleanup required)
- `TestVenvLockSymlinkAcquire` — symlink target after acquire equals the acquirer's pid; second acquire fails when the lock is held; live pid holder is preserved by `_clear_stale_venv_lock_symlink`
- `TestBootstrapNeedsFullIsCheap` — `bootstrap_needs_full` never forks the venv python (sentinel-based assertion); reports "needs full" when stamp signature doesn't match
- `TestVenvPipNeverTouchesSystemPython` — `pip install` always runs through the venv interpreter (PEP 668 compliance), enforced via a python-call shim that fails the test if any pip invocation comes from outside `.claude-pace-maker/venv`
- `TestHookLogsFallbackToSystemPython` — fallback warning is emitted to `hook_debug.log`, throttled to once per hour, and the throttle marker is cleared on successful `bootstrap_full`

### Migration (2.28.x → 2.29.0)
- Upgrade the plugin (`claude plugin install` / marketplace update), then run `pace-maker doctor` or any `pace-maker` command (SessionStart also bootstraps).
- Optional clean reinstall of runtime state (config/DB preserved if you skip step 3):
  1. `claude plugin remove claude-pace-maker` (optional)
  2. `rm -rf ~/.claude/plugins/cache/*/claude-pace-maker` (optional cache clear)
  3. `rm -rf ~/.claude-pace-maker/.python_deps` (legacy per-interpreter dep marker from pre-venv versions)
  4. Reinstall plugin; first run creates `~/.claude-pace-maker/venv`
- If bootstrap appears stuck: `rm -f ~/.claude-pace-maker/.venv.lock.link` then `pace-maker doctor`
- Bumping a dependency version is a one-line edit in `requirements.txt`; existing installs detect the new sha256 on the next hook invocation and re-install automatically.

## [2.28.0] - 2026-05-22

### Added
- **Plugin bootstrap with `bootstrap-plugin.sh`** — New two-mode bootstrap script replaces ad-hoc dep-install logic scattered across `hook.sh`. `bootstrap_light` (filesystem wiring only, no pip) runs on every hook invocation with ~0ms overhead. `bootstrap_full` (pip deps + verification + `.bootstrap_ok` marker) runs only on `session_start` or when the marker is absent. Marker filename is `sha256(abs_python_path)[:16]` so multiple interpreters get distinct markers; marker content embeds `DEPS_SIGNATURE` so stale markers are detected when deps change.
  - `scripts/bootstrap-plugin.sh` — `bootstrap_light`, `bootstrap_full`, `bootstrap_verify`, `bootstrap_needs_full`, `resolve_python`, `resolve_cli_python`, `_ensure_python_deps_for` with `flock`-based concurrent install guard and `.failed` marker short-circuit
  - `scripts/hook.sh` — trimmed to entry point only; sources bootstrap, runs `--light` unconditionally and `--full` only on `session_start` or missing marker
  - `install.sh` — plugin-mode delegates to `bootstrap_full` instead of duplicating logic
- **`pace-maker doctor` command** — Diagnoses and repairs broken plugin installs without requiring the `pacemaker` Python package to be importable. Locates plugin root via `CLAUDE_PLUGIN_ROOT` → `install_source` file → glob search, prints symlink/CLI/dep-marker/bootstrap status with verbose output, then triggers `bootstrap_full` and runs `pace-maker status` as a smoke test.
  - `scripts/doctor.sh` — self-contained diagnostic + repair script
  - `src/pacemaker/user_commands.py` — `pace-maker doctor` CLI subcommand wired to `_execute_doctor()` / `_find_doctor_script()`

### Fixed
- **Bare `pip install` fallback violates PEP 668** — When `pip install --user` failed, the bootstrap silently retried with bare `pip install` (no `--user`), bypassing PEP 668 protections on Debian/Ubuntu, Homebrew, and managed CI environments. Fix: removed the `|| bare-pip` fallback entirely. On `--user` failure the script now writes a `.failed` marker immediately and surfaces `Run: pace-maker doctor` to the user. Subsequent invocations short-circuit on the marker with no further pip attempts.
  - `scripts/bootstrap-plugin.sh` — `_ensure_python_deps_for()`: single `pip install --user` call; failure → `.failed` marker + doctor message
  - `tests/test_bootstrap_plugin.py` — mutation-discriminating test: shim fails `--user`, succeeds bare pip, logs all calls; asserts no bare-pip call in log

## [2.27.0] - 2026-05-20

### Fixed
- **`Retry-After` header ignored on 429 responses** — When the Anthropic OAuth API rate-limited a request it returned a `Retry-After` header (observed value: ~3405s), but `record_429()` ignored it entirely and used its own exponential backoff starting at 600s. This caused a cascade: pace-maker retried after 600s, got another 429, escalated to 1200s, retried again — accumulating up to 5 consecutive 429s over ~2 hours before finally reaching the 3600s cap. Fix: `record_429(retry_after_seconds=None)` now accepts the server hint and uses `max(computed_exponential, retry_after)` so the server's window is always respected. Additionally, when `Retry-After > 30s`, within-call retries (2s/4s sleeps) are skipped immediately rather than burning time on sleeps that are orders of magnitude too short.
  - `src/pacemaker/usage_model.py` — `record_429()` accepts `retry_after_seconds` parameter
  - `src/pacemaker/api_client.py` — extracts `Retry-After` header in both `fetch_usage()` and `fetch_user_profile()`, passes to `record_429()`, early-exits within-call retries when header exceeds threshold
  - 8 new tests in `tests/test_api_backoff.py` (`TestRecord429RetryAfterHeader` × 5, `TestFetchUsageBackoffIntegration` × 3)
- **`poll_interval` default was 60s instead of 300s** — `install.sh` wrote `"poll_interval": 60` to every fresh `config.json`, causing 5× more API calls per hour than intended (60 calls/hour vs 12). `constants.py` and `hook.py` both had the correct 300s default, but the install template overrode it. This was the root cause of repeated 429 rate-limit storms on active machines. Fixed install template to write 300s.
  - `install.sh` — default config template: `poll_interval: 60` → `300`

## [2.26.0] - 2026-05-19

### Fixed
- **Fallback mode: subsequent 5h/7d window rollovers not detected** — In `_get_synthetic_snapshot()`, Branch 1 (`stored_rollover_5h is not None`) had higher priority than the fresh-rollover check (`five_rolled`). After the first rollover was persisted and `resets_at_5h` advanced, any further rollover of that same boundary went undetected: Branch 1 reused the stale first-rollover offset against the full accumulated cost, producing persistently inflated utilization (e.g. ~68% when the true post-window usage was near zero). Fix: swapped branch priority so `five_rolled=True` always triggers a fresh rollover computation first; Branch 1 (stored offset) is only used when no new rollover has occurred (`five_rolled=False`). Same fix applied to the 7-day window.
  - `src/pacemaker/usage_model.py` — priority swap in `_get_synthetic_snapshot()` for both 5h and 7d windows
  - 2 new tests in `tests/test_synthetic_snapshot_rollover.py` (`TestSubsequentRolloverWhenStoredRolloverExists`)

## [2.25.0] - 2026-05-18

### Fixed
- **Tier-mismatch calibration writes coefficients to wrong slot** (#68): When the Claude API returned 429 and pace-maker entered fallback mode, `_detect_tier()` could return "20x" for a 5x-only user (stale/incorrect profile cache). This caused three cascading failures: (1) wrong tier stored in `fallback_state_v2`, (2) synthetic pacing used ~4x-too-low coefficients during outage, (3) `calibrate_on_recovery()` wrote calibrated coefficients to the "20x" slot permanently while the "5x" slot stayed at defaults. Fix: `calibrate_on_recovery()` now re-detects tier at recovery time (when API is back up and fresh data is available), compares against the stored tier, and skips calibration entirely on mismatch (synthetic predictions used wrong coefficients, so the error ratio would be garbage). After successful calibration, `_purge_stale_calibrations()` deletes any `calibrated_coefficients` rows for non-active tiers, cleaning up historical pollution from this bug
  - `src/pacemaker/usage_model.py` — tier mismatch guard in `calibrate_on_recovery()`, new `_purge_stale_calibrations()` method
  - 5 new tests in `tests/test_tier_mismatch_calibration.py`, updated `tests/test_usage_model_pressure.py`

## [2.24.0] - 2026-05-16

### Fixed
- **pipx install: missing hook scripts** — `pre-tool-use.sh`, `subagent-start.sh`, and `subagent-stop.sh` were absent from `setup.py` `data_files`, so pipx installs shipped only 4 of 7 hooks. All 7 are now listed explicitly
- **pipx install: Python modules not found** — `install.sh` looked for pacemaker source only at `$SCRIPT_DIR/src/pacemaker` (dev) or `$SCRIPT_DIR/pacemaker` (stale path). When running from the pipx share dir the package lives in the venv's site-packages. Fix: derive venv root as `dirname(dirname($SCRIPT_DIR))` and use `find` on `lib/` — works identically on Linux and macOS without relying on the system Python's import path
- **pipx install: `pace-maker` CLI not installed** — no `pace-maker` entry point existed; `install_cli` fell through with a warning. Fix: symlink `<venv>/bin/pace-maker` → `~/.local/bin/pace-maker` in the pipx case; fallback generates a wrapper script pointing at the venv Python (shebang rewritten via portable `python3 -c` instead of `sed -i`, which behaves differently on macOS vs Linux)
- **Missing `pyyaml` dependency** — `pyyaml` is imported by `danger_bash_rules.py`, `core_paths.py`, `clean_code_rules.py`, and `excluded_paths.py` but was absent from both `pyproject.toml` and `setup.py`, causing `No module named 'yaml'` on fresh installs. Added `pyyaml>=6.0` to both files and added a pyyaml presence check + install step to `install.sh`
- **`SyntaxWarning` on Python 3.14** — help text in `user_commands.py` contained `\s` in a regular string literal, triggering `SyntaxWarning: "\s" is an invalid escape sequence` on Python 3.14+. Fixed by escaping to `\\s`

### Added
- **`pace-maker` entry point in package metadata** — added `pace-maker = "pacemaker.user_commands:main"` to both `pyproject.toml` `[project.scripts]` and `setup.py` `entry_points`, so `pipx install` exposes `pace-maker` directly without a separate CLI copy step

## [2.23.0] - 2026-05-13

### Removed
- **Random/failover hook model expressions**: Removed `_try_expression_dispatch()` and random (`*`) / failover (`|`) dispatch from inference registry, CLI command parsing, and status display
- **Minimum Claude Code version check**: Removed `min-claude-version` CLI command, version probe, status display, and `min_claude_version` config default
- **Transcript reader window expansion**: Removed backward window expansion and ghost entry filtering from `get_last_n_messages_for_validation()`

### Changed
- **CLI wrapper**: Rewritten `scripts/pace-maker` from bash to python3
- **plugin.json**: Version synced to 2.22.0

## [2.22.0] - 2026-05-13

### Added
- **Agent activity tracking** (#6): `register_agent`, `record_action`, `mark_agent_ended`, `purge_agents`, `update_agent_heartbeat`, `list_active_tree` in session_registry for cross-session agent visibility
- **PostToolUse action recording**: `record_action` wired into PostToolUse hook for live tool trail display
- **Heartbeat clears ended_at**: Agent heartbeat SQL clears `ended_at` so alive agents stay active

## [2.21.1] - 2026-05-13

### Fixed
- **Intent validation parallel tool_use window bug**: When Claude made parallel tool calls (multiple Write/Edit in the same API response), Claude Code wrote each content block as a separate JSONL transcript entry. `get_last_n_messages_for_validation(n=2)` picked up the last 2 assistant entries — both tool_use with empty text — missing the text entry containing the INTENT declaration. The regex was correct; the text never reached it. Fix: (1) filter ghost entries (thinking blocks with no text and no tools) so they don't inflate the window, (2) expand backward to include the nearest text-containing entry when the n-window has no text. 13 new tests in `tests/test_parallel_tool_intent_validation.py`

## [2.21.0] - 2026-05-13

### Added
- **Minimum Claude Code version check (story #66)**: SessionStart hard-blocks with an actionable stderr message when the installed Claude Code version is below pace-maker's configured minimum (`2.1.39`). Version probe via `subprocess.run(["claude", "--version"], timeout=5)` with fail-open on any failure (binary not found, timeout, parse error). Version status persisted to `~/.claude-pace-maker/version_status.db` (single-row upsert, WAL mode, 5s read timeout). Downstream hooks (PreToolUse, Stop) check `version_block_active` in state and return `{"continue": True}` immediately when set. Recovery is automatic when version is updated. CLI: `pace-maker min-claude-version [show|set X.Y.Z]`. Status display: green/red/yellow in `pace-maker status`
  - `src/pacemaker/claude_code_version.py` — `ClaudeCodeVersion` dataclass with `parse()`, `compare()`, `is_below()`, `probe_installed_version()`
  - `src/pacemaker/version_status_db.py` — SQLite DB with env override `PACEMAKER_VERSION_STATUS_PATH` and test-mode enforcement
  - `src/pacemaker/version_check.py` — `perform_session_start_version_check()` with full fail-open wrapper
  - 47 unit tests in `tests/test_claude_code_version.py`, 10 integration tests in `tests/test_version_check_integration.py`
- **Random selection & sequential failover hook model expressions (story #67)**: Two new multi-model dispatch shapes without synthesis overhead. Random (`m1*m2[*mN]`) picks one model uniformly at random per invocation. Failover (`m1|m2[|mN]`) tries models left-to-right, advances on failure. Both fall back to Anthropic SDK on total failure. Supported models: sonnet, opus, haiku, gpt-5.4, gpt-5.5, gemini-flash, gemini-pro. Short aliases: gem-flash→gemini-flash, gem-pro→gemini-pro, gpt-5→gpt-5.5, codex→gpt-5.5. Operator precedence: competitive (`+`) → random (`*`) → failover (`|`) → single. Mixed operators rejected at parse time. CLI: `pace-maker hook-model sonnet*opus` or `pace-maker hook-model sonnet|opus`. Status display: random in magenta, failover in yellow
  - `src/pacemaker/inference/random_failover.py` — parsers, dispatchers, SDK fallback
  - `src/pacemaker/inference/registry.py` — `_try_expression_dispatch()` helper, routing
  - 48 tests in `tests/test_random_failover.py`

### Fixed
- **Per-session interaction time restored**: Hook now uses per-session interaction time tracking, preventing cross-session LLM validation interference

## [2.20.1] - 2026-04-28

### Fixed
- **Stop hook blocking legitimate stoppages when background agents / scheduled wakeups are in flight**: The stop-hook validator (`src/pacemaker/prompts/stop/stop_hook_validator_prompt.md`) had a "BACKGROUND TASKS ARE REAL" exception, but its keyword list was too narrow ("running in background", "background job", "I'll be notified when it completes", "waiting for background", "run_in_background", "background process") and missed the way Claude actually phrases async delegation in practice — phrases like *"two agents in flight"*, *"will report consolidated findings when both return"*, and *"agent returns"* slipped past detection. Worse, the exception was framed as a single bullet inside the "agent still running fallacy" section, so when the LLM validator processed the conversation top-to-bottom and reached the strict "ALL DEVELOPMENT WORK REQUIRES E2E EVIDENCE" block (or saw "show-stopper" / "production blocking" framing from earlier user messages), it would override the exception and BLOCK the stop, trapping Claude in an awake state while delegated subagents were still working. This wasted context, burned tokens, and prevented the legitimate asynchronous workflow Claude Code is designed to support
- **Stop hook now recognizes `ScheduleWakeup` as a parallel async mechanism**: The validator previously knew only about `run_in_background=True` and treated scheduled wakeups as "Claude avoiding completion". Both mechanisms automatically re-awaken Claude when ready, so both must trigger the APPROVED path. Added explicit recognition of scheduled-wakeup signals: "scheduled wakeup", "scheduled to resume", "ScheduleWakeup", "wakeup at", "next firing", "I'll resume in", "scheduled fire-time", "the loop will continue at", "scheduled re-entry", "drives the loop closure", "explicit wakeup", and similar
- **Stop hook now has an explicit precedence clause**: The expanded "BACKGROUND TASKS / SCHEDULED WAKEUPS ARE REAL (HIGHEST PRECEDENCE)" section now states explicitly that this exception OVERRIDES "show-stopper / blocker / critical / production blocking" framing, the E2E-evidence requirement (the in-flight agents may BE doing the E2E work — demanding it from the orchestrator before they return is impossible by definition), "analysis paralysis" suspicion (delegation IS the action being taken), user urgency phrases ("can't release", "must complete this session", "ASAP"), and apparent unfinished work in the LAST MESSAGE (it IS being worked on, asynchronously). Only a visible launch FAILURE (error / exception / "agent crashed" / "wakeup rejected") with no recovery in progress overrides the exception
- **Stop hook now has a precedence reminder at the top of the E2E section**: A one-line reminder was added to the top of "ALL DEVELOPMENT WORK REQUIRES E2E EVIDENCE" pointing back to the background/wakeup exception, so the LLM validator does not lose the precedence rule when it reaches the strict E2E block. The "WHEN TO BLOCK" bullet about "agent/slash command still running" was also updated to reference both background tasks AND scheduled wakeups as the legitimate exceptions
- **Net behavior**: When Claude's last message announces background-agent delegation or a scheduled wakeup (alone or in combination), the stop hook now correctly returns APPROVED and lets the runtime resume Claude when the async work completes, instead of forcing Claude to stay awake and burn context

## [2.20.0] - 2026-04-18

### Added
- **Memory Localization — git-tracked `.claude-memory/` with auto-linking (story #65)**: New feature that makes Claude Code's per-project memory portable across clones by symlinking the central `~/.claude/projects/<encoded>/memory/` folder to a repo-local `.claude-memory/` directory that developers commit to git. Three flows: (A) **SessionStart auto-link** — when `.claude-memory/` exists at the git root, the hook replaces the central memory folder with a symlink to it; local always wins, central content is safely renamed to `memory.bak_localize` then deleted only after symlink succeeds, with rename-back rollback on OSError. (B) **CLI seed** `pace-maker localize-memory` — copies central memory contents into `<repo>/.claude-memory/` then replaces central with symlink; refuses if `.claude-memory/` already exists. (C) **CLI unlink** `pace-maker memory-localization unlink` — removes the symlink and copies `.claude-memory/` contents back to central; leaves the repo folder in place. Config gate `memory_localization_enabled` (default `true`) togglable via `pace-maker memory-localization on/off/status` and displayed in `pace-maker status`. On all success states (`linked_fresh`, `replaced_with_symlink`, `relinked`, `already_linked`, `raced_but_ok`), the hook injects a nudge via `hookSpecificOutput.additionalContext` telling Claude the memory is git-tracked
- **Path discovery without re-implementing encoding**: Flow A derives the encoded central folder from SessionStart `hook_data.transcript_path` (`Path(transcript_path).parent`); Flow B/C scan `~/.claude/projects/*/*.jsonl` matching the project's cwd. No re-implementation of Claude Code's path-encoding scheme
- **Safety invariants**: `assert_safe_to_destroy(path)` requires `path` under `CENTRAL_BASE` and `path.name == "memory"` before any rmtree; `replace_with_symlink_atomic` renames to `.bak_localize`, symlinks, rmtree's the backup — on OSError the rename is reversed; `_is_under` uses canonicalize-parent-only boundary check so symlink leaves do not escape
- **Optimistic race handling**: On `FileExistsError` during symlink creation, re-classify; if now `correct_symlink` return `raced_but_ok` (two concurrent SessionStart hooks for the same project race safely to convergent state)
- **`PACEMAKER_CENTRAL_BASE` test-mode enforcement**: Mirrors `PACEMAKER_SESSION_REGISTRY_PATH` precedent — `core.py` raises `RuntimeError` when `PACEMAKER_TEST_MODE=1` and the env var is unset, preventing tests from accidentally polluting real `~/.claude/projects/`. `CENTRAL_BASE` resolved dynamically per access via module-level `__getattr__` so per-test `monkeypatch.setenv` changes take effect
- **Classification states**: `missing`, `correct_symlink`, `wrong_symlink`, `regular_folder`, `permission_denied`, `unknown` — explicit handling for each, unknown states logged and skipped rather than destroyed
- **33 unit tests** across `tests/test_memory_localization_classification.py`, `test_memory_localization_linking.py`, `test_memory_localization_seed_restore.py` — including deterministic race-condition test (`raced_but_ok` via monkeypatched `os.symlink` that creates-then-raises-FileExistsError) and OSError rollback test (monkeypatched `os.symlink` raising OSError, assert backup renamed back and content intact)
- **E2E validation against real Claude Code binary**: Headless `claude -p` in a tmp git repo with `.claude-memory/` pre-seeded with synthetic unique facts; verified Claude's internal memory tooling accesses the central symlinked path (`~/.claude/projects/.../memory/`) which transparently resolves through the symlink to workspace `.claude-memory/` files
- **Project CLAUDE.md Memory Localization section**: Architecture notes, Flow A/B/C descriptions, CLI commands, config gate, key-files map, test-sandbox pattern
- **`pace-maker status` memory-localization line**: Displays `Memory Localization: ENABLED/DISABLED` between Danger Bash and Model Preference

## [2.19.3] - 2026-04-18

### Changed
- **SessionStart intent validation guidance — "Senior Coding Nanny" framing**: Added a NAMING directive to `src/pacemaker/prompts/session_start/intent_validation_guidance.md` instructing Claude to refer to validation blockages as coming from the **"Senior Coding Nanny"** rather than "the hook system", "the hooks blocked me", or similar passive phrasing. The underlying blocker is a reviewer LLM agent making a judgment call on whether the declared INTENT matches the diff — not a dumb regex or a mechanical hook. Renaming the actor surfaces that reality to the user and stops Claude from blaming infrastructure for decisions made by a reasoning agent

## [2.19.2] - 2026-04-16

### Fixed
- **Stop hook death spiral on valid E2E evidence**: When the stop hook rejected an E2E evidence table, it injected the rejection as an `isMeta: true` user message. The assistant responded with a short "I'm waiting" message. On the next stop attempt, the backwards-walk context evaluator saw the short message as the "last message" — not the E2E table. Each rejection generated a new short response, pushing the real evidence further down and creating an infinite rejection loop. Fix: `build_stop_hook_context()` in `transcript_reader.py` now filters `isMeta` entries and short (<200 char) assistant responses that immediately follow META messages. Real substantive content (>200 chars) after META is preserved. 5 new tests in `test_stop_hook_meta_filtering.py`
- **Overly rigid E2E evidence format check**: The stop hook validator prompt demanded exact column headers (`| # | AC | Test Description | How Performed | Real System / Data | Observed Result |`) for FORMAT B. Real E2E evidence tables from subagents used similar but different headers like `| # | Test | Command | Captured Output | Result |` — containing the same substantive information (test name, execution method, real captured output, pass/fail) but with different column names. Added FORMAT C to `stop_hook_validator_prompt.md` accepting any markdown table with 3+ rows of real commands, real captured output, and per-row results regardless of exact column headers

## [2.19.1] - 2026-04-15

### Added
- **Cross-Session Awareness Registry (story #64)**: New feature that prevents "rogue agent" hallucinations when multiple Claude Code sessions work concurrently on the same repository. Shared SQLite registry at `~/.claude-pace-maker/session_registry.db` (WAL mode, 2s busy_timeout) tracks live sessions keyed on canonical workspace root resolved via `git rev-parse --show-toplevel` (fallback `os.path.realpath(os.getcwd())`). Sibling discovery fires at SessionStart (startup/resume), at SubagentStart via `hookSpecificOutput.additionalContext`, periodically every 5 PreToolUse calls per agent_id, and before destructive Bash commands (injected into Stage 2 danger_bash validation context). Heartbeats on every hook invocation (SessionStart, SubagentStart, UserPromptSubmit, PreToolUse, PostToolUse, Stop, SubagentStop, Notification, PreCompact, SessionEnd) with 20-minute stale-row purge. Config gate `cross_session_awareness_enabled` (default true) with CLI toggle `pace-maker cross-session-awareness on/off`. Best-effort graceful unregistration on SessionEnd. Fail-open semantics: all registry operations wrapped in broad exception handlers, hook path never crashes on registry errors
- **`pace-maker sessions list` CLI command**: Renders active sibling sessions with workspace, PID, start time, last seen. Stale-row filter (>20 min) applied at render time
- **`pace-maker cross-session-awareness on/off` CLI command**: Toggles the feature flag in `~/.claude-pace-maker/config.json`
- **Namespace-safe state access**: All non-SessionStart CSA handlers use defensive `state.get("cross_session_awareness")` pattern so mid-session config enable/disable does not crash subsequent hooks
- **`PACEMAKER_SESSION_REGISTRY_PATH` test-mode enforcement**: `db.py` raises `RuntimeError` when `PACEMAKER_TEST_MODE=1` is set but the env var is unset, preventing tests from accidentally polluting the live registry
- **Multi-process concurrency test**: `test_three_concurrent_heartbeats_succeed` uses real `multiprocessing.Process` (fork-based) to verify WAL + busy_timeout handles 3 concurrent writers without crash or corruption
- **Project CLAUDE.md Cross-Session Awareness Registry section**: Architecture notes, key file map, CLI reference, config gate, and state schema

### Fixed
- **CSA state pollution across concurrent workspaces (critical bug in 2.19.0 story before ship)**: The original story design assumed `~/.claude-pace-maker/state.json` was per-session, but it is a single global file shared across all live Claude Code sessions. The `cross_session_awareness` namespace was a flat dict, so when a pace-maker session wrote `{"workspace_root": "/.../claude-pace-maker", ...}`, it overwrote a concurrent code-indexer session's cached workspace_root. The code-indexer session's next hook then queried siblings in the pace-maker workspace and received pace-maker sibling sessions, leaking across unrelated repositories. Fix: scope the entire CSA namespace by `session_id` so each session reads and writes only its own sub-dict `state["cross_session_awareness"][<session_id>] = {workspace_root, seen_agent_ids, tool_use_counter}`. Added 6 session-scoping regression tests and a legacy-flat-format migration path. Verified via live outside-in reproduction: a session launched in `/tmp` sees zero pace-maker siblings, a session launched in the pace-maker workspace sees only pace-maker siblings (never the `/tmp` one). `on_session_end` now GCs the session's sub-dict to prevent unbounded growth of state.json. See `src/pacemaker/session_registry/_csa.py` and `tests/test_session_registry_csa_session_scoping.py`
- **Pre-tool hook `_csa_result` UnboundLocalError**: `_csa_result` was declared deep inside the `run_pre_tool_hook` try block, so any exception before that line (malformed stdin, JSON decode errors, transcript path resolution) caused the outer `except Exception` handler to crash with `UnboundLocalError` when calling `_merge_csa_reminder(..., _csa_result)`. Fix: hoisted the initializer to the first statement inside the try block. Added `test_fails_open_on_invalid_stdin_json_no_unbound_local_error` regression test that feeds invalid JSON to the hook and asserts `{"continue": True}` fail-open
- **`build_periodic_reminder` UnicodeEncodeError (surrogate pair)**: `_REMINDER_HEADER` used `\ud83d\udd14` (UTF-16 surrogate pair escape for 🔔) which Python holds in memory but crashes on UTF-8 encoding (e.g., `safe_print` to stdout). Would have broken AC3 (periodic reminder every 5th PreToolUse) in production. Fix: changed to `\U0001F514` (single-codepoint escape). Added three encoding-safety tests for all nudge builders that call `.encode("utf-8")` on the builder output
- **SubagentStart double `hookSpecificOutput` emission**: The refactor that extracted `_emit_subagent_additional_context()` helper called it twice (once for intent validation guidance, once for CSA banner), emitting two JSON objects concatenated on stdout. Claude Code's hook parser expects exactly one JSON object per SubagentStart invocation, so one message would be silently dropped. Fix: accumulate both context strings into a local list and emit once at the end of the handler with blank-line separator. Added integration test that verifies exactly one JSON object is emitted containing both context texts
- **AC3 periodic reminder dropped on Write/Edit return paths**: `_csa_result.get("periodic_reminder")` was only merged into `hookSpecificOutput` on the `tool_name not in ["Write", "Edit"]` path. The Write/Edit branch had 8 return sites that all skipped the merge (no file_path, master disabled, feature disabled, non-source file, unknown tool, approved, blocked, exception handler). Fix: added `_merge_csa_reminder(response, csa_result)` helper and wrapped every Write/Edit return with it. Added 10 parameterized wiring tests covering all 8 return paths
- **Regressions in existing test files from hook.py CSA wiring**: Updated mock signatures in `test_two_stage_validation.py`, `test_stage2_classification_parsing.py`, `test_pre_tool_hook.py`, `test_clean_code_rules_e2e.py`, `test_langfuse_orchestrator_incremental_spans.py`, and `test_secrets_e2e.py` to match the new reviewer-identity tuple return shape and state isolation fixtures. No assertion weakening — only mock-shape corrections
- **`tests/conftest.py` registry isolation**: Added autouse fixture that sets `PACEMAKER_SESSION_REGISTRY_PATH` to a per-test tmp path under the fake HOME, preventing pre-existing tests that happen to trigger a CSA path from polluting the live registry

### Changed
- **Version bump 2.18.2 → 2.19.1**: Minor bump for the cross-session awareness feature (planned as 2.19.0) plus a patch bump for the pre-ship state-pollution fix documented above
- **`scripts/pace-maker`**: Restored to bash shim (had been accidentally converted to Python, breaking the plugin install path's 5 CLI wrapper tests)
- **`src/pacemaker/constants.py`**: Added `DEFAULT_DANGER_RULES_PATH` constant so `_csa.on_pre_tool_use` and the main danger_bash block share a single source of truth instead of duplicating the `os.path.expanduser("~/.claude-pace-maker/danger_bash_rules.yaml")` literal

## [2.18.2] - 2026-04-14

### Fixed
- **Competitive expression CLI regex**: `pace-maker hook-model gpt-5.4+gemini-flash->haiku` was silently dropped by `parse_command()` because the competitive-expression regex character class `[a-z0-9-]+` did not include the literal `.`. The canonical form advertised in help text therefore never reached the hook-model handler — only the legacy alias `gpt-5+...` worked by accident. Character class widened to `[a-z0-9.\-]+`; semantic validation is still delegated to `parse_competitive()`. New tests added for both `gpt-5.4` and legacy `gpt-5` competitive parse paths via `parse_command`

### Changed
- **Centralized model alias map**: Extracted `KNOWN_MODELS` and `SHORT_ALIASES` into a new leaf module `src/pacemaker/inference/model_aliases.py` imported by both `competitive.py` and `codex_provider.py`. Eliminates the hardcoded inline `gpt-5 → gpt-5.4` check previously duplicated in `codex_provider.query()` (Messi rule 4, anti-duplication). Single source of truth; no circular import between sibling providers
- **Stale docstrings/comments updated**: `gpt-5` references in docstrings and comments across `code_reviewer.py`, `constants.py`, `inference/provider.py`, `inference/registry.py`, `intent_validator.py`, and `user_commands.py` replaced with canonical `gpt-5.4` (backward compat note retained where helpful)

## [2.18.1] - 2026-04-14

### Fixed
- **gpt-5.4 Codex CLI model identifier**: `gpt-5.4` is now the canonical model token for Codex CLI (ChatGPT account subscription). The previous token `gpt-5` is retained as a backward-compatible alias that transparently maps to `gpt-5.4` — existing configs and competitive expressions using `gpt-5` continue to work without change. The Codex CLI subprocess always receives `-m gpt-5.4`, fixing the `ERROR: The 'gpt-5' model is not supported` failure that caused the competitive reviewer pipeline to fall back to SDK solo

## [2.18.0] - 2026-04-08

### Added
- **Stop hook E2E enforcement protocol**: Replaced narrow story/epic-only E2E gate with a 3-step protocol covering ALL development work (story/epic, bug fixes, feature additions, behavioral refactors). Step 1 detects development work from session context; Step 2 checks for valid exits (EXIT A: specific not-applicable justification validated by LLM; EXIT B: verbatim user waiver quote, identical rules to TDD override); Step 3 requires E2E evidence in accepted format before allowing stop
- **E2E evidence formats**: Stop hook now accepts FORMAT A (`E2E TEST COMPLETION REPORT` from `e2e-test-heuristic.md` standard with CHANGED CODE COVERAGE + REGRESSION COVERAGE + OVERALL VERDICT) or FORMAT B (E2E Evidence Table with `#`, `AC`, `Test Description`, `How Performed`, `Real System / Data`, `Observed Result` columns); running pytest or claiming "tests pass" explicitly rejected
- **Stop hook exit valve counter**: New `consecutive_stop_blocks` field in session state prevents infinite block loops — increments on each BLOCKED stop, resets to 0 on any tool use (PostToolUse handler), releases on 5th consecutive block (`STOP_EXIT_VALVE_THRESHOLD = 4`); "EV" activity event recorded on activation
- **`STOP_EXIT_VALVE_THRESHOLD` module constant**: Replaces local variable, imported by tests to eliminate threshold duplication across files
- **Minimum 3 E2E tests per acceptance criterion**: `e2e-test-heuristic.md` now mandates happy path + edge case + error/boundary test per AC, enforced by stop hook's minimum row count requirement
- **All-dev-work E2E scope in standards**: `testing-quality-standards.md` updated to state E2E is mandatory for all development (not just story/epic), stop hook enforcement noted, completion criteria strengthened to require accepted format with 3+ rows and real captured output

### Fixed
- **`test_blockage_telemetry.py` stale count**: Pre-existing test failure fixed — category count assertion corrected from 6 to 7 to reflect `intent_validation_dangerbash` category added with Danger Bash feature

## [2.16.0] - 2026-04-07

### Added
- **5 new default clean code rules**: `type-safety-erosion` (TypeScript `any`, Java raw types, C# `dynamic`, Go `interface{}`, Kotlin `!!`), `ignored-error-return` (Go `_, err` discard, Java/Kotlin discarded Result), `unhandled-async` (missing `await`, `async void`, fire-and-forget Promises), `hardcoded-config` (env-specific URLs/ports/paths distinct from secrets and magic numbers), `unsafe-string-interpolation` (command injection and XSS via string interpolation, extends sql-injection coverage)

### Changed
- **Replaced `mutable-defaults` with `unsafe-defaults`**: Generalizes Python-only mutable default argument rule to cover JS/TS module-level mutable defaults and Java/Kotlin static mutable fields used as defaults
- **Patched 5 rule descriptions for multi-language coverage**: `exception-handling` (adds Go `val, _ := fn()` idiom), `resource-leak` (adds Java try-with-resources, C# using, Go defer), `path-traversal` (adds Java/Go/Node examples), `concurrency-hazard` (generalizes from Python global/module-level to Go/Java/C#/JS), `hidden-magic` (adds JS eval, Java/Kotlin reflection, Go reflect, C# dynamic)
- **Default rule count**: 20 → 25

## [2.15.0] - 2026-04-06

### Added
- **Competitive multi-model review pipeline** (#63): New `hook_model` expression syntax `m1+m2[+m3]->synthesizer` dispatches 2–3 reviewers in parallel and synthesizes results; supported models: `auto`, `sonnet`, `opus`, `haiku`, `gpt-5`, `gemini-flash`, `gemini-pro`
- **`inference/competitive.py`** (#63): Core module with `parse_competitive()` (validates expression), `run_competitive()` (parallel dispatch + synthesis), `_dispatch_reviewers()` (ThreadPoolExecutor with per-reviewer timeout), `_synthesize()` (synthesis phase with bounded timeout)
- **Synthesis formatter prompt** (#63): Synthesizer acts as formatter not judge — mechanically consolidates verdicts: any BLOCK from any reviewer → BLOCKED; all APPROVED → APPROVED; does not add or remove concerns
- **Reviewer verdict logging at DEBUG** (#63): First 300 chars of each reviewer's raw response logged via `log_debug()` for synthesis quality evaluation (`MAX_REVIEW_LOG_CHARS = 300`)
- **`COMPETITIVE REVIEW MODE:` section in `pace-maker help`** (#63): Documents expression syntax, model aliases, supported reviewers, failure modes, and examples
- **Named constants for timeouts and sizing** (#63): `REVIEWER_WAIT_TIMEOUT_SEC = 60`, `SYNTHESIS_TIMEOUT_SEC = 30`, `MIN_REVIEWERS = 2`, `MAX_REVIEWERS = 3` replace magic numbers throughout `competitive.py`

### Changed
- **`pace-maker status` competitive display** (#63): Shows full expression (e.g. `opus+gpt-5->haiku`) in ANSI blue instead of "competitive" + separate "reviewers:" breakdown line
- **PreToolUse hook timeout** (#63): Bumped from 60s to 120s in `~/.claude/settings.json` to accommodate 2-phase pipeline (reviewer dispatch + synthesis) without mid-execution kill
- **Synthesis timeout bounded** (#63): `_synthesize()` wraps synthesizer call in `future.result(timeout=SYNTHESIS_TIMEOUT_SEC)` — timeout → first-survivor-wins; avoids indefinite block

### Fixed
- **Individual phase timeouts** (#63): Per-reviewer timeout (`futures_wait(timeout=60s)`) and synthesis timeout (`future.result(timeout=30s)`) replace a single unbounded outer timeout, ensuring partial results are always preserved on slow reviewers

## [2.14.0] - 2026-04-05

### Added
- **Gemini CLI inference provider** (#54): Two new hook model options — `gemini-flash` (→ `gemini-2.5-flash`) and `gemini-pro` (→ `gemini-2.5-pro`) — using Google Gemini CLI subprocess with stdin prompt injection (avoids process-list exposure)
- **Short CLI aliases** (#54): `pace-maker hook-model gem-flash` and `pace-maker hook-model gem-pro` accepted as aliases, stored canonically as `gemini-flash`/`gemini-pro`
- **Reviewer identity tracking for Gemini** (#54): `[REVIEWER:gem-flash]` and `[REVIEWER:gem-pro]` tags in governance event `feedback_text`; displayed as `[Gem]` (cyan) in claude-usage monitor
- **GEM-FLASH / GEM-PRO in `pace-maker status`** (#54): Short display names shown instead of raw model strings
- **Fallback chain for Gemini** (#54): Gemini failure falls back to auto (Anthropic) then fail-open; same chain as Codex provider
- **`GeminiProvider` in `inference/` package** (#54): `GeminiProvider` exported from `inference/__init__.py`; `inference/` subdirectory now deployed by `install.sh`

## [2.13.0] - 2026-04-05

### Added
- **Danger bash CLI CRUD commands** (#62): Full command-line management matching clean-code rules UX — `pace-maker danger-bash list/add/remove/restore/modify/on/off`
- **`danger_bash_cli.py` helper module** (#62): Thin CLI dispatcher with argument parsing, regex validation on add (`re.compile` before write), category validation, and clear error messages
- **CRUD functions in `danger_bash_rules.py`** (#62): `add_rule()`, `remove_rule()`, `restore_rule()`, `modify_rule()`, `_write_config()` (atomic write with directory creation), `format_rules_for_display()` (source tags, pattern truncation, stable sort)
- **`pace-maker status` shows Danger Bash** (#62): Displays ENABLED/DISABLED state alongside Intent Validation and TDD
- **Help text updates** (#62): All danger-bash commands in `pace-maker help` with DANGER BASH RULES documentation section
- **Same-ID warning in loader** (#62): `load_rules()` logs warning when custom rule ID matches a default (skips custom, uses default)
- **54 CRUD unit tests** (#62): Comprehensive coverage for add/remove/restore/modify, validation, atomic write, display formatting

### Changed
- **CLI title** (#62): Updated from "Credit-Aware Adaptive Throttling" to "Credit-Aware Adaptive Throttling... and much more"

## [2.12.0] - 2026-04-05

### Added
- **Danger Bash intent validation** (#58): Two-phase validation for dangerous Bash commands — Phase 1 regex gate fast-rejects commands matching danger rules when no `INTENT:` declaration is present (no LLM call); Phase 2 LLM validates intent-to-command alignment when `INTENT:` is present
- **55 default danger bash regex rules** (#58): `danger_bash_rules_default.yaml` with 25 Work Destruction (WD) rules and 30 System Destruction (SD) rules covering git destructive operations, file deletion, process killing, and infrastructure commands
- **`danger_bash_rules.py` module** (#58): Loads bundled defaults, merges with user customizations from `~/.claude-pace-maker/danger_bash_rules.yaml`, pre-compiles regex patterns at load time, and matches commands against compiled rules (same merge strategy as clean code rules)
- **`intent_validation_dangerbash` blockage category** (#58): New blockage category with "Danger Bash" label for telemetry and blockage stats
- **483 parametrized regex tests** (#58): Comprehensive test coverage for all 55 rules including loader, match (WD and SD categories), performance, and edge cases
- **Reviewer identity tracking** (#60): `resolve_and_call_with_reviewer()` returns `(response, reviewer_name)` tuple; reviewer identity threaded through intent_validator to hook to blockage_events details JSON; governance event `feedback_text` prefixed with `[REVIEWER:xxx]` tag
- **`_refresh_codex_usage()` on fallback** (#60): Codex usage stats refreshed when Codex inference fails and falls back to auto provider

### Changed
- **PreToolUse hook tool matching** (#58): Expanded from `Write|Edit` to include `Bash` tool for danger bash validation (existing Write/Edit validation unchanged)
- **Installer updated** (#58): Deploys `danger_bash_rules_default.yaml` config file alongside existing YAML configs

### Fixed
- **Codex PAYG billing crash** (#59): `_parse_last_token_count()` no longer crashes when Codex CLI returns null primary/secondary fields for PAYG billing plans
- **`limit_id` column in `codex_usage` table** (#59): Added with idempotent `ALTER TABLE` migration; wired migration call in hook.py SubagentStop handler

## [2.11.0] - 2026-04-04

### Added
- **Clean code rules merge strategy** (#55): YAML config now stores only custom rules and deletion markers, not defaults. `load_rules()` merges at runtime: defaults minus deleted, overrides applied at position, custom appended
- **`_load_custom_config()`**: Reads YAML returning `{rules, deleted_rules}` with validation for missing files, empty YAML, invalid types, and malformed entries
- **`_write_config()`**: Atomic write via temp file + `os.replace()` with orphan cleanup on failure (replaces `_write_rules`)
- **`_migrate_snapshot()`**: One-time migration strips old snapshot copies of defaults, preserving only genuine overrides and custom rules
- **`get_rules_metadata()`**: Returns `[{id, source}]` with source as "default", "override", or "custom" for display tagging
- **Source tags in CLI**: `pace-maker clean-code list` now shows `[default]`, `[override]`, `[custom]` tags per rule
- **4 new security rules**: `credential-construction`, `path-traversal`, `resource-leak`, `concurrency-hazard`
- **58 unit tests + 7 integration tests** covering all 24 acceptance criteria

### Changed
- **Default rules refactored from 25 to 20**: Merged redundant rules (`bare-except` + `swallowed-exceptions` → `exception-handling`, 4 size rules → `blob-size`, 2 mock rules → `mock-abuse`, `undeclared-fallbacks` → `silent-degradation`), removed context-dependent rules (`missing-comments`, `missing-invariants`, `excessive-indirection`, `commented-code`), sharpened descriptions for micro-review detectability
- **`add_rule()`**: Only writes custom rule to YAML, clears deletion marker if re-adding
- **`remove_rule()`**: Deletion marker for defaults, direct removal for custom, removes override AND suppresses default
- **`modify_rule()`**: Override copy for defaults, in-place for custom, strips `id` from updates
- **`format_rules_for_display()`**: Optional `config_path` parameter for source tagging

## [2.10.0] - 2026-04-04

### Added
- **Codex GPT-5 usage tracking** (#57): New `src/pacemaker/codex_usage.py` module extracts subscription rate limits from Codex session JSONL files (`~/.codex/sessions/YYYY/MM/DD/*.jsonl`) after each codex subagent run
- **`codex_usage` SQLite table**: Single deterministic record (`id=1`, `INSERT OR REPLACE`) in `usage.db` storing `primary_used_pct`, `secondary_used_pct`, `primary_resets_at`, `secondary_resets_at`, `plan_type`, and `timestamp` — same pattern as `api_cache` and `backoff_state`
- **SubagentStop hook integration**: Automatically captures codex rate limits when `hook_model` contains "gpt" or "codex"; wrapped in isolated try/except to never break existing hook logic
- **18 new unit tests**: `tests/test_codex_usage.py` covering JSONL parser (valid data, missing fields, malformed JSON, no sessions, historical fallback, mtime-based file selection) and SQLite read/write (single record, overwrite, DB errors)

## [2.7.0] - 2026-03-30

### Added
- **Multi-model inference provider abstraction** (#53): New `src/pacemaker/inference/` package enabling non-Anthropic models for hook validation
- **`InferenceProvider` abstract base class** with `ProviderError` exception for provider-agnostic inference
- **`AnthropicProvider`**: Wraps existing `claude_agent_sdk` calls with automatic sonnet↔opus fallback on usage limits
- **`CodexProvider`**: Shells out to OpenAI Codex CLI (`codex exec`) for GPT-5 inference with 120s timeout
- **Provider registry**: `get_provider()` factory, `resolve_model_for_call()` for per-call-site defaults, `resolve_and_call()` orchestrator with cross-vendor fallback chain (selected provider → auto/Anthropic → fail-open)
- **`hook_model` config setting**: New setting separate from `preferred_subagent_model` — controls which model pace-maker uses for its own inference (intent validation, code review, stop hook)
- **`pace-maker hook-model` CLI command**: Set hook inference model via `pace-maker hook-model [auto|sonnet|opus|gpt-5]` (both real CLI and pseudo-CLI)
- **Hook model in status/help**: `hook_model` value displayed in `pace-maker status` and `pace-maker --help`
- **29 new unit tests**: `test_inference_provider.py` covering provider contracts, CodexProvider subprocess handling, registry routing, resolve_and_call fallback chain, and config defaults

### Changed
- **Refactored all 5 inference call sites** to use `resolve_and_call()` provider abstraction:
  - `intent_validator.py`: stop hook validation, intent declaration check, stage 1 validation, stage 2 unified validation
  - `code_reviewer.py`: code review validation
- **Sync wrappers bypass async functions**: Refactored sync wrappers (`call_sdk_validation`, `_call_sdk_intent_validation`, `_call_stage1_validation`, `_call_stage2_validation`) to call `resolve_and_call()` directly, avoiding nested event loop errors
- **claude-usage display**: Relabeled "Model:" to "Subagent:" for `preferred_subagent_model`, added new "Hook Model:" line showing `hook_model` value

## [2.6.0] - 2026-03-30

### Added
- **Governance event feed** (#52): New `governance_events` SQLite table records intent validation rejections (IV), TDD enforcement failures (TD), and clean code violations (CC) with full feedback text, project name, and session ID
- **`record_governance_event()`**: Writes governance events to SQLite with WAL mode and 5s timeout, returns True/False (never raises)
- **`cleanup_old_governance_events()`**: Purges events older than 24h, called from SessionStart hook
- **Hook integration**: Governance events recorded at all 3 rejection paths alongside existing `record_blockage()` calls
- **13 new unit tests**: `test_governance_events.py` covering table creation, IV/TD/CC insertion, success/error returns, concurrent writes, and cleanup

## [2.5.0] - 2026-03-26

### Added
- **8 new Messi-derived clean code rules**: `mock-in-e2e`, `over-engineering`, `code-duplication`, `orphan-code`, `unbounded-loops`, `missing-invariants`, `excessive-indirection`, `hidden-magic` — total rules now 25 (was 17)
- **16 new unit tests** for Messi rules including rule ID uniqueness guard

### Changed
- **Enhanced 4 existing rule descriptions**: `undeclared-fallbacks` (covers alternative code paths, "just in case" logic), `swallowed-exceptions` (covers unchecked return values, explicit handling strategies), `over-mocking` (focused on unit test scope), `large-files` (specific thresholds: Scripts >200, Classes >300, Modules >500)

## [2.4.0] - 2026-03-24

### Fixed
- **Stage 2 rejection categorization non-deterministic** (#51): Replaced fragile keyword matching (`clean_code_keywords` list) with deterministic `CLASSIFICATION:` structured output parsing from stage 2 code review responses. All stage 2 rejections now correctly categorize as `intent_validation_cleancode` instead of being silently miscategorized as `intent_validation`
- **Stage 1 intent validation false rejections**: Softened the stage 1 declaration check prompt to accept `INTENT:` marker anywhere in the message, not just at the start. Added explicit guidance and valid examples showing mid-message intent declarations

## [2.3.0] - 2026-03-10

### Removed
- **Legacy pacing algorithm**: Removed `calculate_logarithmic_target()` and `calculate_delay()` from calculator module — adaptive algorithm now runs unconditionally
- **`use_adaptive` parameter**: Removed from `calculate_pacing_decision()` signature — no longer needed since adaptive is the only algorithm
- **`algorithm` key from pacing decisions**: Return dict no longer contains `"algorithm": "adaptive"` or `"algorithm": "legacy"` — the Algorithm display line in claude-usage-reporting monitor is removed

### Added
- **20 acceptance tests**: `test_legacy_removal.py` validates all legacy code paths are removed and adaptive runs unconditionally

## [2.2.1] - 2026-03-10

### Fixed
- **Fallback mode 5-hour window rollover** (#46): `_get_synthetic_snapshot()` now correctly filters accumulated costs by the rollover boundary timestamp, reporting only post-rollover usage instead of inflated values from the prior window
- **Fallback rollover persistence independence** (#46): `_get_synthetic_snapshot()` now persists rollover state independently, eliminating the ordering dependency on `get_reset_windows()` being called first
- **7-day fallback rollover** (#46): Same rollover fix applied to the 7-day window path, ensuring consistent behavior across both window types

## [2.2.0] - 2026-03-09

### Added
- **`pace-maker install claude-usage-monitor` command**: New subcommand installs the claude-usage-monitor tool from its repository (Story #45)
- **HTTPS-first git auth detection**: `detect_git_auth()` now tries plain HTTPS before falling back to SSH, improving compatibility with public repositories
- **Independent test runner**: `scripts/run_tests.sh` runs each test file in its own pytest process with a 30-second timeout, eliminating SQLite WAL contention hangs during test suite execution

### Fixed
- **install.sh CLI path detection**: Corrected detection of the pace-maker CLI executable path during installation
- **Python 3.9 version checks**: All version gating now correctly handles Python 3.9 (requirement lowered from >=3.10 to >=3.9)
- **`--version` flag verification**: Installer now verifies the deployed CLI responds correctly to `--version`
- **SQLite WAL contention in tests**: Resolved hangs caused by concurrent test files sharing WAL-mode databases in the same pytest process
- **Naive datetime bug**: Fixed remaining naive datetime comparisons that caused crashes when mixing timezone-aware and naive objects

### Changed
- **Minimum Python version**: Lowered from >=3.10 to >=3.9 to broaden supported environments

## [2.1.0] - 2026-03-08

### Fixed
- **SA indicator color on stop**: SubagentStop now correctly shows the blue indicator instead of an incorrect color
- **LF indicator gating**: Langfuse (LF) indicator is only shown when a trace was actually pushed, not on every hook invocation
- **SM indicator gating**: Secrets Masking (SM) indicator is only shown when secrets were actually masked in the trace, not on every sanitize call

## [2.0.0] - 2026-03-08

### Added
- **Global API poll coordination** (#43): SQLite-backed singleton ensures only one session polls the Claude API at a time, eliminating redundant concurrent requests across parallel sessions
- **Activity events table**: New `activity_events` SQLite table records hook invocations with timestamps for activity indicator computation
- **Hook instrumentation**: All hook entry points record activity events for accurate timing and settings-awareness
- **Activity indicator help text**: `pace-maker help` now documents all activity indicator symbols (PL, LF, SM, SS, SA) and their color meanings
- **PL indicator colors**: Pacing (PL) indicator uses blue/yellow/red to reflect normal/warning/critical pacing state
- **Fallback coefficients in status**: `pace-maker status` displays the active cost-to-utilization coefficients, including calibrated fallback values
- **COEFFICIENTS section in help**: `pace-maker help` includes an explanation of how fallback mode coefficients work and how they are calibrated

### Fixed
- **Naive/aware datetime mismatch**: Replaced all `datetime.now()` and `datetime.utcnow()` calls in `hook.py` and supporting modules with `datetime.now(timezone.utc)`, eliminating crashes in the pacing engine caused by mixing naive and aware datetime objects
- **Activity indicator timing**: Corrected timing windows used to determine whether recent activity qualifies for indicator display
- **SS indicator gating**: SessionStart (SS) indicator now fires only when new secrets are detected, not on every session start
- **SM indicator placement**: Secrets Masking (SM) indicator fires in the orchestrator after `sanitize_trace()` completes, ensuring it reflects actual masking results
- **Global poll coordination code review findings** (#43): Addressed follow-up issues identified during code review of the SQLite poll coordination feature

## [1.19.0] - 2026-03-07

### Added
- **Complete JSON-to-SQLite migration**: All remaining state management (fallback state, backoff state, API cache, profile cache) migrated from JSON files to `UsageModel` SQLite tables, eliminating TOCTOU races between concurrent sessions
- **Test safety guard**: `conftest.py` now sets `PACEMAKER_TEST_MODE=1` to prevent test runs from polluting the production SQLite database

### Removed
- **Dead `api_backoff.py` module**: Deleted legacy JSON-based backoff implementation replaced entirely by `UsageModel` SQLite in v1.18.0
- **Dead fallback JSON code paths**: Removed all remaining read/write paths that previously fell back to JSON files for state storage

## [1.18.0] - 2026-03-07

### Added
- **Resilient Fallback Mode**: When the Claude API returns 429 errors, pace-maker enters fallback mode and synthesizes utilization estimates from accumulated token costs. Includes automatic state machine transitions (NORMAL → FALLBACK → NORMAL), per-session cost tracking in SQLite, and rollover-safe window projections
- **UsageModel — Single Source of Truth**: New `UsageModel` class (`src/pacemaker/usage_model.py`) unifies all usage data access. Stateless between calls with all state in SQLite WAL mode. Both pace-maker hooks and claude-usage monitor read from the same source
- **Coefficient Calibration**: When the API recovers after a fallback period, compares synthetic predictions against real API values. Auto-adjusts cost-to-utilization coefficients via weighted average, stored per tier (5x/20x) in `calibrated_coefficients` SQLite table
- **SQLite State Migration**: Fallback state, API cache, backoff state, and profile cache moved from JSON files to SQLite tables (`fallback_state_v2`, `api_cache`, `backoff_state`, `profile_cache`). Eliminates TOCTOU races between concurrent sessions
- **Accumulated Cost Tracking**: `accumulated_costs` table with INSERT-only concurrency-safe cost accumulation (no read-modify-write). Idempotent per-session deduplication prevents double-counting
- **Pressure Tests**: 23 new tests covering 5h/7d cycle switching, coefficient calibration, rollover handling, and edge cases

### Fixed
- **Rollover detection in synthetic mode**: Fixed production bug where `_project_window()` returned `five_rolled=False` after `get_reset_windows()` persisted the projected window. Now checks persisted `rollover_cost_5h/7d` as primary indicator
- **Stale JSON fallback guard**: `is_fallback_active()` no longer lets stale `fallback_state.json` override empty SQLite table during transition period
- **Tier-aware calibration**: `calibrate_on_recovery()` stores under detected tier (e.g., "20x") from profile cache, not hardcoded "5x"
- **Per-project fallback lock**: Scoped fallback lock file path to prevent cross-project interference

## [1.17.0] - 2026-02-22

### Added
- **Version bump TDD bypass**: Stage 1 validation now skips TDD enforcement for version-bump-only changes to core path files, avoiding unnecessary test declarations for trivial version string updates

## [1.11.0] - 2026-02-11

### Fixed
- **Per-turn token counting**: Generation observations now report tokens for the current turn only, not accumulated across the entire transcript. Fixes inflated cost reporting (e.g. $3.74 reported vs actual ~$0.02 per turn)
- **Subagent transcript path detection**: Search new Claude Code 2.1.39+ nested directory structure (`<session-id>/subagents/agent-*.jsonl`) with backward compatibility for old flat structure

### Added
- **Subagent generation observations**: Subagent traces now include `generation-create` events with token usage and cost, matching main session behavior
- **Per-turn token counting tests**: 3 tests for turn boundary detection and token scoping
- **Subagent generation tests**: 4 tests for subagent cost tracking

## [1.10.0] - 2026-02-10

### Fixed
- **Langfuse trace pipeline**: Fixed 12 bugs in trace/span lifecycle (deferred push, pending trace flush, subagent state corruption, BrokenPipeError protection)
- **Generation observation**: Added `generation-create` event to stop hook for Langfuse totalCost computation (traces/spans alone don't compute cost)

### Added
- **BrokenPipeError protection**: All stdout writes use `safe_print()` to prevent hook crashes

## [1.9.0] - 2026-02-09

### Fixed
- **Intel prompt value formats**: Enforce strict decimal/code formats to prevent text-based values that break the parser

## [1.8.0] - 2026-02-08

### Added
- **Prompt Intelligence (Intel)**: Per-prompt metadata telemetry (`§` intel lines with frustration, specificity, task type, quality, iteration)
- **Intel Langfuse Integration**: Parsed intel attached to Langfuse traces as `intel_*` metadata keys for dashboard filtering
- **Intel Guidance Prompt**: Session-start injection of intel symbol vocabulary
- **Langfuse Provisioner E2E Tests**: End-to-end test coverage for auto-provisioning

## [1.7.0] - 2026-02-06

### Added
- **Secrets Management**: Sanitizes sensitive data (API keys, tokens, passwords) from Langfuse trace outputs before pushing

### Fixed
- **Langfuse Tool Output Capture**: Fixed tool output capture for accurate trace content

## [1.6.0] - 2026-02-05

### Added
- **Langfuse Auto-Provisioning**: Automatic API key provisioning with configurable URL via `pace-maker langfuse configure`
- **Langfuse Status Display**: Shows provisioning URL and connectivity in `pace-maker langfuse status`

## [1.5.0] - 2026-02-04

### Added
- **Daily Log Rotation**: One log file per day (`pace-maker-YYYY-MM-DD.log`), 15 days retention
- **Enhanced Status Display**: Shows versions, Langfuse connectivity, 24-hour error counts
- **Mypy Type Fixes**: Resolved all type errors in langfuse modules

## [1.4.1] - 2026-02-04

### Added
- **Langfuse telemetry integration**: Direct HTTP API integration for tracing Claude Code sessions
- **Blockage telemetry tracking**: Track and report intent validation blockages via CLI stats
- **Model preference to status display**: Shows preferred model in pace-maker status output
- **Stale data detection**: Resilient pacing calculations handle stale/missing data gracefully

### Fixed
- **Intent validation message count**: Fixed to n=2 (minimum required because Claude Code writes text content and tool_use as separate transcript entries)
- **TDD blockage tracking**: Proper tracking of TDD enforcement blockages
- **Stop hook tempo checker**: More permissive handling of incomplete context

### Changed
- **Package description**: Updated to reflect full feature set (pacing, intent validation, TDD enforcement, Langfuse telemetry)

## [1.5.0] - 2025-12-09

### Added
- **Two-stage validation system**: Separates fast declaration checking (Stage 1, ~2-4s) from comprehensive code review (Stage 2, ~10-15s)
- **Stage 1 (Fast Declaration Check)**: Uses Sonnet to validate intent declaration exists with all required components
- **Stage 2 (Comprehensive Code Review)**: Uses Opus (with Sonnet fallback) for deep code quality validation
- **TDD enforcement CLI**: `pace-maker tdd on|off` command
- **Clean code rules CLI**: `pace-maker clean-code list|add|remove` commands
- **Core paths CLI**: `pace-maker core-paths list|add|remove` commands
- **Log level control**: `pace-maker loglevel 0-4` command (0=OFF, 1=ERROR, 2=WARNING, 3=INFO, 4=DEBUG)
- **Externalized clean code rules**: `~/.claude-pace-maker/clean_code_rules.yaml`
- **Externalized core paths**: `~/.claude-pace-maker/core_paths.yaml`
- **Centralized logging system**: Configurable log levels across all modules

### Changed
- **Message extraction**: Combines last 2 messages to handle Claude Code's text/tool call splitting
- **Stage 1 model**: Changed from Haiku to Sonnet for better intent detection
- **Stage 2 response format**: Returns "APPROVED" text instead of empty string for pass
- **Model naming**: All models use generic aliases (claude-sonnet-4-5, claude-opus-4-5, claude-haiku-4-5) that auto-update
- **Prompt organization**: Reorganized into pre_tool_use/, common/, stop/, session_start/, user_commands/ directories
- **Exception handling**: Validation now fails closed (blocks) on errors instead of failing open
- **Intent declaration requirement**: Must be in SAME message as Write/Edit tool (not in prior messages)

### Fixed
- **Installer**: Now correctly copies Python modules to `~/.claude/hooks/pacemaker/`
- **Model names**: Fixed non-existent claude-haiku-4 model name
- **Thinking budget**: Increased from 1000 to 1024 (API minimum requirement)
- **PyYAML dependency**: Added for python3.11 compatibility

## [1.4.0] - 2025-12-03

### Added
- **Pre-tool intent validation**: Claude must declare intent (FILE, CHANGES, GOAL) before code modifications
- **Light-TDD enforcement**: Core code paths (`src/`, `lib/`, `core/`, `source/`, `libraries/`, `kernel/`) require test declarations or explicit user permission to skip
- **Clean code validation**: Blocks 15 categories of violations including hardcoded secrets, SQL injection, bare except clauses, magic numbers, mutable defaults, over-mocked tests, and logic bugs
- **Code-intent alignment checks**: Detects scope creep, missing functionality, and unauthorized deletions
- **5-hour limit toggle**: `pace-maker 5-hour-limit on|off` command
- **Intent validation toggle**: `pace-maker intent-validation on|off` command
- **Test report**: `reports/pre_tool_validation_test_report.md` documenting all validation behaviors

### Changed
- Pre-tool validator uses Opus as primary model with Sonnet fallback
- Message context expanded to 5 messages (4 text-only + 1 full with tool parameters)

## [1.3.1] - 2025-11-XX

### Added
- Subagent reminder system for main context delegation
- Session lifecycle tracking (tempo) with AI validation

## [1.3.0] - 2025-11-XX

### Added
- Weekend-aware throttling algorithm
- 12-hour preload allowance for weekday starts
- 95% safety buffer targeting

## [1.2.0] - 2025-11-XX

### Added
- Dual window support (5-hour and 7-day limits)
- Adaptive delay calculation

## [1.1.0] - 2025-11-XX

### Added
- CLI interface (`pace-maker` command)
- Configuration file support

## [1.0.0] - 2025-11-XX

### Added
- Initial release
- Basic credit throttling via PostToolUse hook
- SQLite usage database
