<p align="center">
  <img src=".github/assets/banner.svg" alt="UnityDev Core: token-efficient Unity game development for Claude Code" width="100%">
</p>

<p align="center">
  <a href="https://github.com/ClaudesPlanarch/unitydev/archive/refs/heads/main.zip"><img src="https://img.shields.io/badge/⬇_Download-UnityDev-2ee6c5?style=for-the-badge&labelColor=0b1020" alt="Download UnityDev" height="42"></a>
  &nbsp;
  <a href="#-run-it-in-the-terminal"><img src="https://img.shields.io/badge/▶_Run_it-in_the_terminal-5b8cff?style=for-the-badge&labelColor=0b1020" alt="Run it in the terminal" height="42"></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Claude_Code-plugin-d97757?style=flat-square" alt="Claude Code plugin">
  <img src="https://img.shields.io/badge/Unity-2021.3%20→%206-000000?style=flat-square&logo=unity&logoColor=white" alt="Unity 2021.3 to Unity 6">
  <img src="https://img.shields.io/badge/Python-3.8%2B%20stdlib-3776ab?style=flat-square&logo=python&logoColor=white" alt="Python 3.8+">
  <img src="https://img.shields.io/badge/tests-42%20passing-2ea44f?style=flat-square" alt="42 tests passing">
  <img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="MIT license">
</p>

---

**UnityDev Core** turns Claude Code into a careful Unity collaborator that gets **more done per token**.

It remembers your project between sessions, so you stop re-explaining the game. It survives compaction and restarts without losing the thread. It stops Claude from reading `Library/`, binary assets and huge scene files. It loads graphics, physics, vehicle, AI and networking expertise **only when a task needs it**.

> It can't raise Claude's usage limits or promise a fixed saving. It cuts the waste: repeated explanations, unneeded reads and rewrites, and lost context.

## ✨ Features

|   | Feature | What you get |
|---|---|---|
| 🧠 | **Project memory** | `.claude/unity-memory/` stores goal, architecture, systems, decisions, bugs and progress. A ~800-token summary loads at session start, and the rest loads on demand. |
| 🔍 | **Auto-detection** | Unity version, URP/HDRP/Built-in, Input System, packages, build scenes, scripting backends and asmdefs, all read from project files. |
| ♻️ | **Context recovery** | Compaction handoffs (PreCompact/PostCompact), a saved session handoff, and `/unitydev:resume` in a new session. |
| 🛡️ | **Unity guards** | Blocks reads of `Library/`, binary assets and oversized YAML. Asks before `.meta`, ProjectSettings and package edits, and before destructive git or `rm` commands. |
| ⚡ | **Code index** | `ud find CarController` or `ud find base:MonoBehaviour` answers "where is X" without scanning the project. |
| 🧯 | **Error dedupe** | `ud errors` collapses compiler and console spam from Editor.log or the Editor bridge into one line per error. |
| 🎚️ | **ECO / BALANCED / MAX** | Match the workflow depth to the task. ECO is the default. |
| 📚 | **29 skills** | 14 domain skills (graphics, physics, animation, vehicles, NPC AI, multiplayer, UI, performance/DOTS…) plus 15 slash commands. |
| 🔌 | **Editor bridge** | An optional Editor-only C# script that exports exact compile errors, a scene outline and selection details to small text files. |

## 🚀 Run it in the terminal

**One-line install** (needs the [Claude Code](https://claude.com/claude-code) CLI):

```bash
curl -fsSL https://raw.githubusercontent.com/ClaudesPlanarch/unitydev/main/install.sh | bash
```

To enable it **only for one Unity project**, run this from inside that project:

```bash
curl -fsSL https://raw.githubusercontent.com/ClaudesPlanarch/unitydev/main/install.sh | bash -s -- --scope project
```

<details>
<summary><b>Or install it by hand</b></summary>

From your terminal:

```bash
claude plugin marketplace add ClaudesPlanarch/unitydev
```

```bash
claude plugin install unitydev@unitydev-marketplace
```

Or from inside Claude Code:

```
/plugin marketplace add ClaudesPlanarch/unitydev
/plugin install unitydev@unitydev-marketplace
```

To try it without installing, [download the zip](https://github.com/ClaudesPlanarch/unitydev/archive/refs/heads/main.zip), unpack it, then run:

```bash
claude --plugin-dir ./unitydev-main/plugins/unitydev
```

</details>

**Then, in your Unity project:**

```
/unitydev:init arcade rally racer for PC and mobile
```

**Requirements:** Claude Code with plugin support, `bash` (Git Bash on Windows), and Python 3.8+ (standard library only). Without Python, the skills still work and the hooks switch themselves off.

## 🎮 Everyday use

| You want to… | Type |
|---|---|
| Build a feature | `/unitydev:build add a drift scoring system` |
| Fix a bug | `/unitydev:fix car flips when landing jumps` |
| Optimize | `/unitydev:optimize traffic AI on mobile` |
| Rendering work | `/unitydev:graphics heat-haze effect on the exhaust` |
| Review changes | `/unitydev:review` |
| Change workflow depth | `/unitydev:eco` · `/unitydev:balanced …` · `/unitydev:max …` |
| Save or find knowledge | `/unitydev:remember` · `/unitydev:recall vehicles` |
| Long session | `/unitydev:compact`, then `/compact`; later `/unitydev:resume` |
| Check state | `/unitydev:status` · `/unitydev:usage` · `/unitydev:cleanup` |

Ordinary prompts work too. The project summary and the domain skills apply automatically inside Unity projects.

## 📊 Overhead

| | Cost |
|---|---|
| Always-on skill listing | ~1.16k tokens (an estimate from `claude plugin details`) |
| Session-start project summary | ~580 tokens on the test project (capped at ~800) |
| Hooks | No model tokens. Outside Unity projects they exit without starting Python. |

Use `--scope project` to keep the plugin out of non-Unity projects entirely.

## 📁 Repository layout

```
.claude-plugin/marketplace.json     marketplace manifest
install.sh                          one-line installer
plugins/unitydev/
  .claude-plugin/plugin.json        plugin manifest
  hooks/hooks.json                  SessionStart · PreToolUse · PostToolUse · PreCompact · PostCompact · SessionEnd
  scripts/ud.sh, ud.py              deterministic memory / context / guard tooling (stdlib Python)
  skills/                           14 domain skills + 15 commands
  integrations/                     optional Editor bridge (C#) + MCP notes
tests/                              42 tests + manifest validation
```

📖 **Full docs:** [plugins/unitydev/README.md](plugins/unitydev/README.md) · **Unity integrations:** [plugins/unitydev/integrations/README.md](plugins/unitydev/integrations/README.md)

## 🧪 Testing

```bash
bash tests/run.sh
```

This runs the unit and integration tests and `claude plugin validate --strict` on the plugin and the marketplace. It also compiles the Editor bridge against Unity API stubs when Mono's `mcs` is installed.

**Verified:** Linux, Claude Code 2.1.x, with live headless sessions. **Not yet verified:** the Editor bridge inside a real Unity Editor, and Windows/macOS paths.

## 📄 License

[MIT](LICENSE)
