# UnityDev Core (`unitydev`)

A Claude Code plugin for Unity game development that aims for the most work done per token. It keeps per-project memory on disk, loads context in tiers, preserves state across compaction and restarts, guards Unity projects against wasteful or risky operations, and loads domain knowledge only when a task needs it.

It cannot raise Claude's usage limits or guarantee any particular saving. It cuts repeated explanations, unnecessary reads and rewrites, and lost context.

## Install

```
/plugin marketplace add ClaudesPlanarch/unitydev
/plugin install unitydev@unitydev-marketplace
```

Local-folder and project-scope options are in the [repository README](../../README.md#install).

## Requirements

- Claude Code with plugin support (built and tested with Claude Code 2.1.337).
- `bash`. On Windows, Claude Code already runs hooks through Git Bash.
- Python 3.8 or later, standard library only. It is found as `python3`, `python` or `py -3`, or set `UNITYDEV_PYTHON`. Without Python the hooks switch themselves off and say so once per session, and the skills still work.
- Optional: the Unity Editor (for batchmode compiles and tests), the .NET SDK (for static compile checks), and a Unity MCP server.

## How it saves tokens

| Mechanism | What it does |
|---|---|
| Tier-1 summary | At session start and after compaction a hook injects a short rule block plus `project.md`, capped at about 800 tokens. That is about 580 tokens on the test project. Outside Unity projects it injects nothing and starts no Python. |
| On-demand skills | 14 domain skills (graphics, vehicles, AI, and so on) load only when relevant. The 15 commands are user-only and are never invoked by the model. |
| Inline command output | `status`, `recall`, `resume`, `usage` and `cleanup` run the script before the model sees the prompt, so they cost zero tool calls. |
| Code index | `ud find <Type>` answers "where is X" from an incremental index of `Assets/` and embedded packages, without scanning the project. |
| Read guards | Reads of `Library/`, `Temp/`, `Logs/`, `obj/`, `Build(s)/` and `UserSettings/` are blocked unless a range is given, and `Library/PackageCache` stays readable. Binary assets are blocked. Large scene, prefab and asset YAML is blocked without `limit`. Re-reading an unchanged file in the same context is blocked, with an escape hatch. |
| Patch over rewrite | The first full `Write` over an existing C# file of more than 150 lines is bounced with a request to use `Edit`. Repeating it goes through. |
| Error deduplication | `ud errors` collapses repeated compiler and console errors from the Editor bridge, Editor.log or piped build output into one line each. |
| Compaction handoff | PreCompact tells the compactor what to keep (task, changes, files, errors, decisions, next steps, testing status) and snapshots touched files. PostCompact stores the summary. SessionEnd saves a handoff. `/unitydev:resume` restores it in a new session. |
| Deterministic scripts | All memory maintenance (dedupe, upsert, pruning, secret redaction, detection) is local Python, not extra model calls. |
| No model or effort overrides | Switching models mid-session discards the prompt cache, so the plugin never does it. Use the native `/model` and `/effort` commands when you want to. |

Measured overhead (`claude plugin details`): about 1.16k tokens always-on for the skill listing, an estimate by the CLI. Hooks have no model-context cost. To keep the plugin out of non-Unity projects entirely, install it with project scope (see the repository README).

## Commands

| Command | Purpose |
|---|---|
| `/unitydev:init [goal]` | Detect Unity version, render pipeline, input handler, packages, build scenes, scripting backends, asmdefs and embedded packages. Create or refresh `.claude/unity-memory/`, build the code index and run the environment checks. |
| `/unitydev:eco [task]` | ECO workflow (default): minimal context, short replies, fewest tool calls, no subagents. |
| `/unitydev:balanced [task] [keep]` | BALANCED workflow: dependency checks, architecture awareness, focused review and tests. |
| `/unitydev:max [task] [keep]` | MAX workflow: deep cross-system analysis and comprehensive validation. Returns to ECO afterwards unless you add `keep`. |
| `/unitydev:build <feature>` | Implement a feature: recall, locate, minimal patches, validate, update memory. |
| `/unitydev:fix <symptom>` | Fix a bug from deduplicated errors and known-bug memory, then record the fix. |
| `/unitydev:optimize <target>` | Profile-driven optimization. Unmeasured findings are labeled as such. |
| `/unitydev:graphics [task]` | Rendering work (URP/HDRP/Built-in, shaders, lighting). The same skill auto-loads for rendering tasks. |
| `/unitydev:review [scope]` | Review uncommitted changes, or named files or systems, for bugs and Unity pitfalls. |
| `/unitydev:remember [fact]` | Save knowledge. With no argument it extracts up to 5 durable facts from the session. |
| `/unitydev:recall [terms]` | Memory overview, or memory plus code-index matches for the terms. |
| `/unitydev:compact [focus]` | Write a concise handoff before you run the native `/compact`. Plugins cannot trigger compaction. |
| `/unitydev:resume` | Continue from the last handoff after a restart or in a new session. |
| `/unitydev:status` | Mode, goal, progress, open bugs, files changed this session, memory size and environment checks. |
| `/unitydev:usage` | Context and token usage measured from the API usage fields in the local session transcript, with UnityDev's own overhead estimated separately. Plan limits are not visible to plugins: use the native `/usage` and `/context`. |
| `/unitydev:cleanup [--dry-run]` | Remove duplicate and obsolete memory entries, prune old history and stale index entries, flag entries that reference deleted files, and check the Tier-1 budget. |

Domain skills, loaded automatically when relevant: `unity-core`, `gameplay`, `graphics`, `physics`, `animation`, `world-building`, `vehicle-systems`, `npc-ai`, `multiplayer`, `ui-development`, `debugging`, `performance` (covers DOTS, Jobs and Burst), `build-management` and `context-management`. Larger references (URP shader and Render Graph templates, a WheelCollider controller skeleton, Jobs and Entities patterns) sit in `references/` folders and are read only when needed.

## Project memory

```
<UnityProject>/.claude/unity-memory/      (outside Assets/, so Unity ignores it)
  project.md        Tier 1: auto-detected block + Goal / Constraints / Notes (~800-token budget)
  architecture.md   systems layout, assemblies, data flow, scene and prefab dependencies
  systems.md        per system: purpose, key scripts, entry points, dependencies
  decisions.md      dated technical decisions
  bugs.md           ## Open / ## Resolved
  progress.md       ## Planned / ## Done
  preferences.md    conventions, performance budgets, platforms, user preferences
  file-index.json   derived code index (git-ignored)
  .state/           session state, handoffs, guard and read tracking, bridge snapshot (git-ignored)
```

- `ud remember <kind> "<text>"` routes facts. The kinds are `goal` (replaces), `constraint`, `note`, `arch`, `system`, `decision`, `bug`, `fixed` ("`<bug words> :: <fix>`" moves the bug to Resolved), `todo`, `done` (removes the matching planned item) and `pref`.
- Entries shaped `Topic: text` update the earlier entry with the same topic instead of adding a duplicate.
- Secret-like values (API keys, tokens, passwords, private keys, JWTs) are redacted before anything is written. Entries are capped at 400 characters.
- The auto-detected block is regenerated when `ProjectVersion.txt`, `manifest.json`, `packages-lock.json` or the relevant ProjectSettings files change. Manual sections are never touched.
- Source code always outranks memory. `/unitydev:cleanup` lists entries that point at files which no longer exist.
- Commit the markdown files if your team wants shared memory. `.state/` and the index are ignored automatically.

## The `ud` script

Skills and the model call `bash "<plugin>/scripts/ud.sh" <command>`. The PreToolUse hook auto-approves only calls to this exact script with safe subcommands. It allows `&&` chains of such calls and one quoted heredoc. It rejects anything containing `$`, backticks, pipes, redirects, other commands, `hook`, `bridge` or `--fix-ignore`. Turn this off with `UNITYDEV_AUTO_ALLOW=0`.

```
init | status | usage | doctor [--fix-ignore] | recall [terms] | remember <kind> <text|-> | forget <substring>
find <Type|path|base:Type> | errors [file|-] [--log] [--warnings] [--max N] | mode [eco|balanced|max] [--keep]
handoff [note|-] | resume | cleanup [--dry-run] | bridge [install|uninstall|status] | editor-path
```

## Hooks

| Event | Behaviour |
|---|---|
| SessionStart | Inject the rules and Tier-1 memory (rules only on `resume`, plus the session's modified files on `compact`). Point to a handoff from a previous session. Reset non-kept modes to ECO. Refresh the auto-detected block if project files changed. |
| PreToolUse (Read, Edit, Write, MultiEdit, NotebookEdit, Bash) | Guards described above. Ask before editing `.meta`, `ProjectSettings/` or the package manifest. Ask before destructive git or `rm` commands that target `Assets`, `ProjectSettings`, `Packages` or `.meta`. Auto-approve `ud` self-calls. |
| PostToolUse | Record reads for de-duplication. Record edited files per session and refresh their entries in the code index. |
| PreCompact | Save a handoff and print compaction instructions, which Claude Code merges into the summary request. Never blocks compaction. |
| PostCompact | Store the compaction summary (secrets redacted) in the handoff. |
| SessionEnd | Save a deterministic handoff: recent requests, modified files, bridge errors. |

All hook handlers exit 0, and failures are logged to `.state/hook-errors.log` (reported by `ud doctor`). Outside a Unity project, found by searching up to 6 parent folders and 2 levels down, the hooks exit without starting Python.

Environment variables: `UNITYDEV_GUARDS=0` (disable guards), `UNITYDEV_READ_DEDUP=0`, `UNITYDEV_AUTO_ALLOW=0`, `UNITYDEV_PROJECT=<path>` (force the project root), `UNITYDEV_PYTHON`, `UNITYDEV_EDITOR_LOG`, `UNITY_EDITOR_PATH`.

## Optional Unity integration

See [integrations/README.md](integrations/README.md). There are two options:

- **Editor bridge:** `ud bridge install` copies one Editor-only script plus its own asmdef into `Assets/Editor/UnityDev/`. It writes deduplicated compile and console errors to `.state/console.json`, and adds Tools > UnityDev menu items for a scene outline and selection details.
- **Unity MCP server:** add one with project scope. The plugin bundles no MCP server, so nothing stays loaded when you don't need it.

## Verification status

- 42 automated tests (`tests/test_ud.py`) cover detection, memory routing and dedupe, secret redaction, cleanup, the index, every hook's input and output, guards and auto-allow (including injection attempts), compaction handoffs, transcript usage parsing and error deduplication.
- `claude plugin validate --strict` passes for the plugin and the marketplace.
- A live headless session with Claude Code loaded the plugin in a fake Unity project. It confirmed the session context, `/unitydev:init`, `/unitydev:status`, the `ud` auto-approval and the binary-asset guard.
- The Editor bridge and the vehicle skeleton compile under Mono `mcs` at C# 7 against API stubs. They have not been run inside a real Unity Editor, so treat that as unverified.
- Tested on Linux only. The Windows path handling (Git Bash, `py -3`, `%LOCALAPPDATA%` Editor.log) is implemented but untested.
