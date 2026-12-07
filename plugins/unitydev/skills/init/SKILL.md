---
name: init
description: Create or refresh UnityDev project memory from detected settings.
argument-hint: [project goal]
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
!`bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh" init`

The output above was produced and saved by the script (static detection; nothing was tested in Unity). Finish in ECO style:
1. Goal from the user, if given: $ARGUMENTS. Save it with `ud remember goal "<goal>"`; don't ask if none was given.
2. Don't copy auto-detected facts into other memory files; architecture.md and systems.md fill up as real work happens.
3. Reply: Implemented / Validation (static detection) / Next (doctor WARN lines only, one line each).
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
