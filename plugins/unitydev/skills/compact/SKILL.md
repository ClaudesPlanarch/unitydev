---
name: compact
description: Write a concise handoff before /compact.
argument-hint: [focus]
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
Write a handoff note of at most 15 lines, no code, under these headings: Task · Done · Files · Errors (unresolved, deduplicated) · Decisions · Next · Testing (static check vs tested in Unity). Focus: $ARGUMENTS
Save it, together with any durable facts not yet in memory, in one Bash call:
```
bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh" handoff - <<'NOTE'
<note>
NOTE
```
Then tell the user in one line: run /compact now (plugins cannot trigger it), or continue later in a new session with /unitydev:resume.
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
