---
name: npc-ai
description: Unity NPC AI: NavMesh (AI Navigation), FSM, behavior trees, utility AI, perception, crowds, AI LOD.
---
# NPC AI

- Navigation: Unity 2022.2+ and Unity 6 use the AI Navigation package (`NavMeshSurface`, `NavMeshModifier`, `NavMeshLink`); the old bake window is legacy. Call `SetDestination` only when the target changes meaningfully; it is asynchronous (check `pathPending`). Validate points with `NavMesh.SamplePosition`. NavMeshObstacle carving is expensive: carve only stationary obstacles (`carveOnlyStationary`).
- Agents: avoidance quality and priority per archetype; `updateRotation = false` to steer rotation yourself; root motion via `updatePosition = false` and `agent.nextPosition`.
- Decision layer: FSM for simple enemies, behavior trees for composable behaviour (Unity Behavior package `com.unity.behavior` on Unity 6, or the project's existing solution), utility AI when many needs compete (score = product of response curves). Keep perception -> blackboard -> decision -> action separate.
- Perception: `OverlapSphereNonAlloc` on a targets layer, then a field-of-view check (dot product vs cos(fov/2)), then a line-of-sight Raycast; hearing via events with a radius; remember last known position with a decay timer. Run every 0.1-0.3 s, staggered, not every frame.
- AI LOD and budgets: tick rate by distance/visibility (near 10-30 Hz, far 1-2 Hz); one manager Update that time-slices N agents per frame instead of N MonoBehaviour Updates; disable Animators and agents far away.
- Crowds: steering behaviours (seek, separation, alignment) for flocks; flow fields or `NavMeshQuery` in jobs for hundreds; ECS for thousands.
- Combat feel: attack tokens/slots to limit simultaneous attackers; pre-placed cover points scored at runtime; telegraph attacks.
- Debug: gizmos for state, target and path in `OnDrawGizmosSelected`; transition logs behind a define.
- Multiplayer: run AI on the server/host only; clients interpolate results.
