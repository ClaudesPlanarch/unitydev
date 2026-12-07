---
name: debugging
description: Unity bug diagnosis: deduplicated errors, null/fake-null, execution order, serialization, domain reload, build-only bugs.
---
# Debugging (stop as soon as the fix is verified)

1. Evidence: `ud errors` (bridge snapshot or Editor.log, deduplicated). Piped output: `<command> 2>&1 | ud errors -`. Never read Editor.log whole.
2. Locate: go straight to file:line; `ud find <Type>`; read only the failing method and direct dependencies.
3. Known issue? `ud recall <2-3 symptom words>`.
4. Hypothesis -> smallest fix -> verify (recompile + `ud errors`, a test, or exact Play Mode steps the user must run).
5. Record: `ud remember fixed "<bug words> :: <cause and fix>"`, or `ud remember bug "..."` if it stays open.

## Common Unity causes
- NullReferenceException: unassigned serialized field (check prefab vs scene overrides), destroyed object, wrong GameObject for GetComponent, cross-object access in Awake.
- Fake null: destroyed objects are `== null`, but `?.`, `??` and `is null` don't detect it.
- MissingReferenceException: references to destroyed objects; unsubscribe events in OnDisable/OnDestroy.
- "The referenced script is missing": deleted/renamed script, lost .meta GUID, class name ≠ file name, or compile errors.
- Data lost after a rename: missing `[FormerlySerializedAs]`.
- Editor-only success: `#if UNITY_EDITOR` paths, AssetDatabase use, Resources path casing, IL2CPP stripping (`link.xml`, `[Preserve]`), AOT issues with generic virtual methods/reflection, scene missing from the build list, stripped shader variants.
- Breaks on the second Play: domain reload disabled, static state persists; reset in `RuntimeInitializeOnLoadMethod(SubsystemRegistration)`.
- Jitter: camera in Update following a FixedUpdate body without interpolation; mixing transform moves with physics.
- Missed collisions: no Rigidbody on either trigger side, layer matrix, fast objects without CCD.
- Coroutines stop when their GameObject is disabled; can't start on inactive objects.
- Animator ignores input: wrong parameter name/hash, culling mode, layer weight 0.
- async: exceptions in `async void` vanish; work continuing after destroy needs `destroyCancellationToken`.

## Tools
- Static compile check without the Editor (IDE-generated .csproj + dotnet SDK): `dotnet build Assembly-CSharp.csproj -nologo -v q 2>&1 | ud errors -`. Call it a static check.
- Batchmode compiles and tests need the Editor closed: see unitydev:build-management.
- Bridge exports (Tools > UnityDev): `scene-outline.txt`, `selection.txt` in `.claude/unity-memory/.state/` to grep instead of reading scene YAML.
- Temporary logs: `Debug.Log($"...", this)` with context; remove them after verification.
