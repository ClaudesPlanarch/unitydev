---
name: physics
description: Unity physics: Rigidbody, colliders, layers, NonAlloc queries, joints, CCD, FixedUpdate timing, 2D physics.
---
# Physics

- Timing: read input in Update, apply forces/velocities in FixedUpdate; interpolate player-visible bodies; move kinematic bodies with `MovePosition`/`MoveRotation` in FixedUpdate; never set `transform.position` on dynamic bodies.
- Fixed timestep (default 0.02 s): lower it only with evidence (vehicles, fast contacts); physics cost scales with step count. Keep Maximum Allowed Timestep bounded.
- Unity 6 names: `linearVelocity`, `linearDamping`, `angularDamping` (Rigidbody and Rigidbody2D).
- Forces: `ForceMode.Force`/`Acceleration` continuous in FixedUpdate, `Impulse`/`VelocityChange` one-shot. Mass ratios beyond ~1:10 between touching bodies destabilize stacks and joints.
- Fast objects: `ContinuousDynamic` or `ContinuousSpeculative` collision detection, or per-step raycasts; thin colliders tunnel.
- Queries: always pass a LayerMask and an explicit `QueryTriggerInteraction`. Use NonAlloc variants (`RaycastNonAlloc`, `OverlapSphereNonAlloc`) with cached arrays; results are unordered and only the returned count is valid. Many rays: `RaycastCommand`/`SpherecastCommand` with Jobs.
- Layer Collision Matrix: disable unused pairs (cheap, large win). Triggers need a Rigidbody on at least one side. Keep `Physics.reuseCollisionCallbacks` enabled to avoid callback allocations.
- `Physics.autoSyncTransforms` stays off; call `Physics.SyncTransforms()` only when moving transforms and querying in the same frame.
- Colliders: primitives > convex mesh > concave mesh (static only); compound colliders as children of one Rigidbody; avoid runtime non-uniform scaling.
- Joints: ConfigurableJoint for custom constraints, break force/torque for destructibles, `massScale`/`connectedMassScale` for stability; ArticulationBody for robotic chains.
- CharacterController: `Move` + `OnControllerColliderHit`; it doesn't push rigidbodies (apply force yourself); skin width about 10% of the radius.
- Let bodies sleep: don't write velocities on idle bodies every frame.
- 2D: separate engine; `Physics2D` queries, Rigidbody2D body types, CompositeCollider2D for tilemaps.
- Determinism: PhysX is not deterministic across platforms; lockstep or rollback needs Unity Physics (DOTS) or server authority.
- Debug: Physics Debugger window (contacts, queries), gizmos in `OnDrawGizmosSelected`.
