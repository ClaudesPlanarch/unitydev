---
name: recall
description: Retrieve project knowledge (memory and code index).
argument-hint: [terms]
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
!`bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh" recall`

Above: the Tier-2 overview. Search terms: $ARGUMENTS
With terms, run `ud recall <terms>` once and answer from both outputs; without terms, summarize the overview in at most 8 lines. Open detail files only if the question requires them.
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
