---
name: remember
description: Save project knowledge to memory.
argument-hint: [fact | kind fact]
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
Input: $ARGUMENTS

Empty input: extract up to 5 durable facts from this session (decisions, systems or scripts created, bugs found or fixed, progress, preferences). Skip anything derivable from code or merely transient.
Save each fact with `ud remember <kind> "<text>"`, all chained with `&&` in a single Bash call. Kinds:
goal (replaces) · constraint · arch · system · decision · bug · fixed ("<bug words> :: <fix>") · todo · done · pref
Shape entries as "Topic: text" so later updates replace them; under ~25 words each; never include secrets.
Reply with the script's one-line result per fact.
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
