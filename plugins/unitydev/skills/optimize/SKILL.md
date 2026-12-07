---
name: optimize
description: Profile-driven performance optimization.
argument-hint: <system, scene or symptom>
disable-model-invocation: true
allowed-tools:
  - Bash(bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh":*)
  - Bash(bash ${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh:*)
---
Target: $ARGUMENTS

1. Evidence: use profiler data the user gave (frame ms, GC alloc, draw calls, device). Without it, inspect only the hot code paths and label findings "unmeasured".
2. Load unitydev:performance (plus graphics, physics or npc-ai if relevant) and rank bottlenecks by expected impact.
3. Apply the top 1-3 fixes as targeted Edits with identical behaviour; skip micro-optimizations without evidence.
4. Validate: compile/logic check, then name the exact profiler measurement that confirms the gain (marker or view, before vs after).
5. Memory: `ud remember pref "Perf budget: ..."` or `ud remember decision "..."` for lasting choices.
6. Reply: Implemented / Changed / Validation (measured vs expected) / Next.
`ud` = `bash "${CLAUDE_PLUGIN_ROOT}/scripts/ud.sh"`
