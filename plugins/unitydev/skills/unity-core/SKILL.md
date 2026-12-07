---
name: unity-core
description: Unity C# rules: Unity 6 vs LTS APIs, serialization/.meta safety, asmdefs, editor code, Input System. Use for any Unity C# change.
---
# Unity core standards

Check the session header (Unity version, pipeline, input handler) before choosing APIs; if missing run `ud status`.

## Version-sensitive APIs
| Prefer (Unity 6 / 6000.x) | Older equivalent | Note |
|---|---|---|
| `Rigidbody.linearVelocity`, `linearDamping`, `angularDamping` | `velocity`, `drag`, `angularDrag` | old names obsolete in Unity 6 (Rigidbody2D too) |
| `FindAnyObjectByType<T>()`, `FindFirstObjectByType<T>()`, `FindObjectsByType<T>(FindObjectsSortMode.None)` | `FindObjectOfType(s)` | available from 2021.3.18 / 2022.2; keep out of hot paths |
| `Awaitable` (`NextFrameAsync`, `WaitForSecondsAsync`) + `destroyCancellationToken` | coroutines | Awaitable 2023.1+, token 2022.2+ |
| `InputSystem.actions` (project-wide actions) | generated wrapper, `PlayerInput` | Input System 1.8+ |
| Cinemachine 3 `Unity.Cinemachine.CinemachineCamera` | CM2 `Cinemachine.CinemachineVirtualCamera` | check the package major version |
| URP Render Graph `RecordRenderGraph` | `Execute`/`Configure` | Unity 6 URP; `Execute` only in Compatibility Mode |
Use `#if UNITY_6000_0_OR_NEWER` / `UNITY_2022_3_OR_NEWER` only when one codebase must support several versions.

## Serialization and assets
- `[SerializeField] private` fields plus properties; public fields only if that is the project convention.
- Renaming a serialized field loses data: add `[FormerlySerializedAs("old")]` (UnityEngine.Serialization).
- MonoBehaviour/ScriptableObject class name must match the file name. Move or rename files together with their `.meta` (GUID); never delete and recreate. Never hand-write `.meta` files for new scripts.
- Not serialized: properties, static fields, Dictionaries, interfaces (unless `[SerializeReference]`), multi-dimensional arrays.
- ScriptableObject assets hold shared config; runtime changes persist only in the Editor, not in builds.

## Null and lifecycle
- UnityEngine.Object overrides `==`: destroyed objects equal null, but `?.`, `??`, `is null` and pattern matching bypass it. Use `if (obj)` or `obj == null` for Unity objects.
- Awake for own references, OnEnable for subscriptions, Start for cross-object references; never rely on Awake order between objects.
- Cache `GetComponent` results; prefer `TryGetComponent`.
- Enter Play Mode Options without domain reload: reset statics in `[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]` and unsubscribe static events.

## Assemblies and editor code
- Respect existing asmdefs: add references rather than moving files; avoid circular references (use interfaces or events).
- `UnityEditor` usage only in Editor folders, Editor-only asmdefs, or inside `#if UNITY_EDITOR`.

## Code quality
- Match existing namespaces, naming and patterns (`ud recall pref`). No new packages or third-party dependencies without asking.
- No per-frame allocations in Update/FixedUpdate/LateUpdate: no LINQ, capturing lambdas, boxing, string building or new collections. Cache `WaitForSeconds`; use `CompareTag`, `Animator.StringToHash`, `Shader.PropertyToID`.
- Missing required references: fail loudly once (`Debug.LogError("...", this)`), not silently every frame.
- Read input in Update, apply physics in FixedUpdate.

## Input
- Input System active: `InputActionReference` fields or `InputSystem.actions`, enable in OnEnable, disable in OnDisable. Old Input Manager: `Input.GetAxis`. "Both": follow the surrounding code.
- UI with Input System needs `InputSystemUIInputModule` on the EventSystem.

## Editor integration (optional)
If Unity MCP tools are present in this session, use them selectively (console errors, scene/component inspection, test runs). Otherwise use files, `ud errors`, and the bridge exports in `.claude/unity-memory/.state/` (`scene-outline.txt`, `selection.txt`).
