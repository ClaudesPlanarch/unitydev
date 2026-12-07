---
name: performance
description: Unity performance: profiling, CPU/GPU bottlenecks, GC, pooling, batching, instancing, LOD/culling, Jobs/Burst/DOTS.
---
# Performance: measure, then fix the biggest bottleneck

1. Evidence: Profiler (CPU timeline, GC Alloc column; Deep Profile only briefly), Profile Analyzer for before/after, Frame Debugger, Memory Profiler package, Rendering Debugger; profile on the target device. Without data, inspect hot paths only and label findings "unmeasured".
2. Classify: main thread (scripts, physics, animation, UI), render thread (submission), GPU (fill rate, overdraw, shaders, resolution), GC/memory spikes, loading hitches.
3. Budgets: 16.6 ms at 60 fps, 33.3 ms at 30 fps; leave ~30% headroom on mobile for thermal throttling.

## CPU
- Kill per-frame allocations: LINQ, capturing lambdas, boxing, string building, `new WaitForSeconds` each time, `GetComponents` without a reusable list.
- One manager loop instead of thousands of MonoBehaviour Updates; time-slice AI, perception and pathfinding; events over polling.
- Pooling: `UnityEngine.Pool.ObjectPool<T>` (2021.1+), pre-warmed, state reset on get.
- Incremental GC on; `ProfilerMarker` around custom systems.
- Physics: collision matrix, primitive colliders, NonAlloc queries, sensible fixed timestep. Animation: culling modes, fewer bones.

## GPU and rendering
- Draw calls/SetPass: SRP Batcher-compatible shaders, GPU instancing for repeated meshes, static batching for static props (costs memory), GPU Resident Drawer (Unity 6) for large static scenes, fewer materials and atlased textures.
- Culling: far plane and `layerCullDistances`, LODGroup with cross-fade, occlusion culling for static interiors, CullingGroup for gameplay.
- Fill rate: fewer transparent layers and particles, lighter post-processing on mobile, render scale/upscaling (STP in Unity 6 URP).
- Shaders: fewer keywords and variants, half precision on mobile. Lighting: bake static, few realtime shadow casters, shadow distance and cascades, Forward+ for many lights.
- Textures: ASTC (mobile), BC7/DXT (desktop), mipmaps for 3D, mipmap streaming for large worlds, max size by on-screen use.

## Loading and memory
Async loading (Addressables, `LoadSceneAsync`), spread instantiation over frames, avoid Resources-folder bloat, release Addressables, check duplicate assets with Addressables Analyze.

## DOTS, Jobs and Burst
Only when profiling shows heavy data-parallel CPU work (thousands of entities, procedural meshes, crowds): `${CLAUDE_SKILL_DIR}/references/dots-jobs-burst.md`.

## Platforms
- Mobile: `Application.targetFrameRate` 30/60, ASTC, minimal post FX, reduced render scale, no realtime shadows on low tiers.
- WebGL: single-threaded by default (no System.Threading; jobs run on the main thread), no compute shaders on WebGL2, memory limits, Brotli/gzip need matching server headers.
- Consoles: follow the platform holder's requirements; verify on dev kits.

Report: bottleneck -> change -> expected or measured gain (ms or %), and what to re-profile.
