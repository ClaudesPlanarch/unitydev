---
name: max
description: MAX workflow for complex, cross-system work.
argument-hint: [task] [keep]
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
!`bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh" mode max`

MAX applies to this task (it replaces rule 7 of the UnityDev rules). If the arguments contain the word "keep", run `ud mode max --keep`; otherwise run `ud mode eco` once the task is complete.
Workflow: map the affected systems (`ud recall <terms>`, `ud find`, read the real dependencies) -> short plan -> implement in reviewable steps -> validate (compile, tests, list what needs Play Mode) -> record decisions with `ud remember decision`.
This command changes the workflow only, not the model's reasoning effort; the user can raise that with the native /effort command.
Task: $ARGUMENTS
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
