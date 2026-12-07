---
name: gameplay
description: Unity gameplay: FPS/TPS controllers, Cinemachine, input actions, inventory, weapons, damage, audio, save/load, events.
---
# Gameplay systems

Reuse first: `ud find <Player|Inventory|Weapon>` and `ud recall <system>` before creating anything new.

## Character controllers
- CharacterController: kinematic, predictable, slopes and steps built in, no forces. Rigidbody: physical interaction, needs interpolation and friction tuning. Keep whichever the project already uses.
- FPS: yaw on the body, pitch on a camera pivot clamped to about ±85°. Mouse delta is already per frame (don't multiply by deltaTime); gamepad stick input is multiplied by deltaTime.
- TPS: camera-relative movement (camera forward projected on the ground plane), rotate toward the move direction with `Quaternion.RotateTowards`. Cinemachine 3: `CinemachineCamera` + `CinemachineOrbitalFollow` + `CinemachineRotationComposer`; CM2: `CinemachineFreeLook`.
- Grounding: `Physics.CheckSphere`/`SphereCast` with a layer mask; coyote time and jump buffer of 0.1-0.15 s; manual gravity for CharacterController.
- Split input -> intent struct -> motor so AI and networking can reuse the motor.

## Input System
- Read `ReadValue<Vector2>()` in Update; buttons with `WasPressedThisFrame()` or `performed` callbacks (unsubscribe in OnDisable).
- Rebinding: `PerformInteractiveRebinding()`, persist with `SaveBindingOverridesAsJson()` / `LoadBindingOverridesFromJson()`.

## Inventory and items
- Item definitions as ScriptableObjects (stable id, icon, max stack); runtime state as plain serializable classes (definition id + count/durability). Never mutate definition assets at runtime.
- Inventory model independent of UI; raise change events for views; save by ids, never by object references.

## Weapons and damage
- `IDamageable` (e.g. `void TakeDamage(in DamageInfo info)`) resolved with `TryGetComponent` on the hit collider or its attached Rigidbody.
- Hitscan: `Physics.Raycast` with a layer mask and `QueryTriggerInteraction.Ignore`. Projectiles: pooled; fast ones use per-step raycasts or ContinuousDynamic.
- Fire rate via a next-fire timestamp; recoil, spread and damage falloff as data (ScriptableObject); weapon data separate from behaviour.

## Audio
- AudioMixer groups (Music, SFX, UI, Voice) and snapshots; expose volume in dB: `Mathf.Log10(Mathf.Max(v, 0.0001f)) * 20f`.
- Pool AudioSources for 3D one-shots; `PlayOneShot` for overlapping 2D sounds; `spatialBlend = 1` for 3D; cap simultaneous voices.
- Import: short SFX Decompress On Load, music Streaming (Vorbis); force mono on mobile where stereo adds nothing.

## Save/load
- Versioned DTOs to JSON (`JsonUtility`, or Newtonsoft if `com.unity.nuget.newtonsoft-json` is installed) under `Application.persistentDataPath`; write to a temp file then replace; migrate by version number.

## Events and state
- C# events for code-to-code, UnityEvent for designer wiring, ScriptableObject event channels for cross-scene decoupling; always unsubscribe.
- State machines: enum + switch for small cases, class-per-state for complex ones; transitions explicit and logged in debug builds.
