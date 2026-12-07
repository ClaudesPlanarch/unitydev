---
name: context-management
description: UnityDev memory and context: what to save or load, Tier-1 budget, handoffs, compaction, resume.
---
# Context tiers
- Tier 1 (injected at session start and after compaction): UnityDev rules + project.md (~800 tokens max). Nothing else loads automatically.
- Tier 2 (on demand): `ud recall` (overview) or `ud recall <terms>` (memory + code index). Read architecture.md or systems.md only for cross-system work.
- Tier 3 (complex tasks only): source files, grep into scene/prefab YAML, skill reference files, bridge exports.

# What to store (durable, non-obvious, one short fact per entry)
| kind | file | example |
|---|---|---|
| goal | project.md (replaces) | Ship vertical slice: drive + race loop |
| constraint | project.md | Targets: PC + Android, 60 fps mid-range |
| arch / system | architecture.md / systems.md | Vehicles: CarController (Assets/Scripts/Vehicles) -> Drivetrain, WheelVisuals |
| decision | decisions.md (dated) | Physics: WheelCollider over raycast for sim feel |
| bug / fixed | bugs.md | fixed: `"<bug words> :: <fix>"` moves the open bug to Resolved |
| todo / done | progress.md | done removes the matching Planned item |
| pref | preferences.md | Naming: _camelCase private fields |
"Topic: text" entries replace the earlier entry with the same topic. Never store secrets (they are redacted), code, logs, or anything derivable from code or git history.

# When
- After a meaningful change (feature done, decision, bug found or fixed): one `ud remember` per fact, chained in one Bash call.
- Long task or nearing compaction: /unitydev:compact writes a handoff. Hooks also act deterministically: PreCompact saves modified files and recent requests and tells the compactor what to keep; PostCompact stores the summary; SessionEnd saves a handoff.
- New session: the start hook mentions an available handoff -> /unitydev:resume.

# Rules
- Source code beats memory. When they disagree, trust the code and fix memory (`ud forget "<substring>"`, then `ud remember`).
- Keep project.md under budget: move detail to architecture.md/systems.md; /unitydev:cleanup removes duplicates and obsolete entries.
- Don't paste memory files into chat or re-load what is already in context.
