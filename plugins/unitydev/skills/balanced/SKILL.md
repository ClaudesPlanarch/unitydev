---
name: balanced
description: BALANCED workflow for normal feature work.
argument-hint: [task] [keep]
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
!`bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh" mode balanced`

Use this mode rule (it replaces rule 7 of the UnityDev rules). If the arguments contain the word "keep", run `ud mode balanced --keep` so it persists across tasks; otherwise run `ud mode eco` when this task is done.
Task: $ARGUMENTS
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
