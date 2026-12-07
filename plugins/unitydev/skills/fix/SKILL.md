---
name: fix
description: Diagnose and fix a bug.
argument-hint: <symptom or error message>
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
Bug: $ARGUMENTS

1. Evidence: if no error text was given, run `ud errors`; also `ud recall <2-3 symptom words>` for known bugs and fixes.
2. Use the unitydev:debugging checklist for likely causes; locate with `ud find`/Grep and read only the failing method and its direct dependencies.
3. Fix the root cause with the smallest Edit; no unrelated refactors.
4. Verify: recompile + `ud errors` (or a static check) and the reproduction steps; say plainly if Play Mode testing is still needed.
5. Memory: `ud remember fixed "<bug words> :: <cause and fix>"` (or `ud remember bug "..."` if unresolved).
6. Reply: Implemented / Changed / Validation / Next. Stop once fixed and verified.
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
