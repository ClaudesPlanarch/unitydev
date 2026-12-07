# Jobs, Burst and Entities (load only for data-parallel hot paths)

## Jobs + Burst (no ECS required)
```csharp
using Unity.Burst;
using Unity.Collections;
using Unity.Jobs;
using Unity.Mathematics;

[BurstCompile]
struct MoveJob : IJobParallelFor
{
    public NativeArray<float3> positions;
    [ReadOnly] public NativeArray<float3> velocities;
    public float dt;
    public void Execute(int i) => positions[i] += velocities[i] * dt;
}
// Schedule early (Update), complete late (LateUpdate) to overlap with main-thread work:
// handle = new MoveJob { positions = pos, velocities = vel, dt = Time.deltaTime }.Schedule(pos.Length, 64);
// handle.Complete();
```
- Allocate persistent NativeArrays once (`Allocator.Persistent`) and dispose in OnDestroy; `Allocator.TempJob` lives at most 4 frames.
- Burst rules: no managed objects, no exceptions in hot code, use `Unity.Mathematics` types (`float3`, `math.*`).
- Transforms: `IJobParallelForTransform` with a `TransformAccessArray`.
- Mesh generation: `Mesh.AllocateWritableMeshData` inside jobs, `Mesh.ApplyAndDisposeWritableMeshData` on the main thread.
- Physics batches: `RaycastCommand.ScheduleBatch`.

## Entities (com.unity.entities 1.x, Unity 2022.3+)
- Authoring MonoBehaviour + `Baker<T>` converts GameObjects in SubScenes to entities.
- Systems: `partial struct MySystem : ISystem` with `[BurstCompile]` `OnUpdate(ref SystemState state)`; iterate with `foreach (var (t, s) in SystemAPI.Query<RefRW<LocalTransform>, RefRO<Speed>>())` or schedule an `IJobEntity`.
- Structural changes (add/remove components, create/destroy) through `EntityCommandBuffer` from an ECB system; prefer enableable components (`IEnableableComponent`) over add/remove for frequent toggles.
- Rendering through Entities Graphics; physics through Unity Physics or Havok packages.
- Use ECS only when the scale justifies the architecture cost; hybrid (GameObjects for player/UI, ECS for crowds/projectiles) is common.
