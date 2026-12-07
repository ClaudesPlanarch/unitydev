# Optional Unity integrations

The plugin works without either option. Both give Claude exact Editor state instead of guesses from files.

## 1. Editor bridge (file-based, no server)

```bash
bash "<plugin>/scripts/ud.sh" bridge install      # or: uninstall | status
```

This copies `UnityDevBridge.cs` and `UnityDev.Bridge.Editor.asmdef` into `Assets/Editor/UnityDev/`, and Unity generates the `.meta` files. The asmdef is Editor-only with no references, so the bridge still compiles when your own scripts have errors, and it never ships in a player build. It targets C# 7.3, so it works on Unity 2019.4 and later, including Unity 6.

What it does:

- Records compile errors and warnings per compilation, and deduplicated console errors, exceptions, asserts and warnings with counts and the first `Assets/` stack frame. Console entries are cleared when entering Play Mode. Everything goes to `.claude/unity-memory/.state/console.json`, which `ud errors` reads in preference to Editor.log.
- Adds three menu items under Tools > UnityDev:
  - Export Scene Outline: writes `.state/scene-outline.txt` (hierarchy with component types, inactive flags and missing scripts).
  - Export Selection Details: writes `.state/selection.txt` (the selected GameObject's serialized fields).
  - Write/Clear Console Snapshot.

These small text files are cheap to grep, unlike scene YAML.

Status: compiled against API stubs with Mono `mcs`, but not yet run in a real Editor. Check the first snapshot after installing.

## 2. Unity MCP server

Unity and the community publish MCP servers that can read the Console, inspect scenes and components, create objects and run tests from Claude. Two community examples are `CoplayDev/unity-mcp` and `CoderGamester/mcp-unity`. Install steps and capabilities change between releases, so follow the README of the server you choose.

Register a server for one project only, so its tools never load anywhere else:

```bash
claude mcp add --scope project <name> -- <command> [args...]
```

Project scope writes `.mcp.json` in the project root. When MCP tools are present, the `unity-core` skill tells Claude to use them selectively (console errors, scene and component inspection, test runs) and to fall back to files, `ud errors` and the bridge otherwise. The plugin bundles no MCP server on purpose, so no tool definitions cost context in sessions that don't need them.
