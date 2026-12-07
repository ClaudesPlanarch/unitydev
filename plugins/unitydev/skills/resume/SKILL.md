---
name: resume
description: Resume work from the last handoff.
argument-hint: [what to focus on]
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
!`bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh" resume`

Continue the work described above. Handoffs and memory can be stale: check the current state of a file before editing it. Start with the next unfinished step unless the user says otherwise: $ARGUMENTS
Reply with a one-line recap, then act.
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
