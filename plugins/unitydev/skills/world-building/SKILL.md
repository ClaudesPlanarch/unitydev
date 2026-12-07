---
name: world-building
description: Unity open worlds: procedural generation, terrain, chunk streaming, Addressables, floating origin, instancing, LOD.
---
# World building

- Decide scale first (world size, streaming radius, platform memory) and record it: `ud remember decision "World: ..."`.
- Precision: float jitter appears roughly 5-10 km from the origin. Use a floating origin (shift world, cameras and particle systems past a threshold and broadcast an event), or keep worlds segmented.
- Streaming: grid cells (e.g. 256-512 m) as additive scenes or Addressable prefabs; load ring around the player cell with hysteresis (load radius > unload radius); `SceneManager.LoadSceneAsync(name, LoadSceneMode.Additive)` with `allowSceneActivation` gating; cap activations per frame; `Resources.UnloadUnusedAssets` sparingly (expensive).
- Addressables: `LoadAssetAsync`/`InstantiateAsync`, always `Release`/`ReleaseInstance`; group by streaming cell; labels for batch loads; build content before the player.
- Procedural generation: deterministic seeds (`System.Random` or `Unity.Mathematics.Random`), chunk seed = hash(worldSeed, chunkCoord); generate off the main thread with Jobs + Burst (`Unity.Mathematics.noise`); build meshes via `Mesh.AllocateWritableMeshData` + `Mesh.ApplyAndDisposeWritableMeshData`; bake mesh colliders in jobs with `Physics.BakeMesh`.
- Chunk lifecycle: pool chunk objects and meshes; stage data -> mesh -> collider across frames; prioritize by distance and view direction.
- Terrain: tiled terrains with neighbours (grouping ID auto-connect), heightmap resolution vs memory, tuned pixel error and base map distance, detail density and distance; URP renders up to 4 terrain layers per pass.
- Vegetation and props: GPU instancing (`Graphics.RenderMeshInstanced`, `RenderMeshIndirect` with GPU culling) or terrain details; LODGroup with cross-fade; impostors for distant trees; HLOD (merged distant chunks) to cut draw calls.
- Culling: baked occlusion culling only works for static, pre-placed content; for procedural worlds use distance culling (`Camera.layerCullDistances`), CullingGroup for gameplay LOD, portals for interiors.
- Navigation: a NavMeshSurface per chunk with NavMeshLinks, or `NavMeshBuilder.UpdateNavMeshDataAsync` for generated chunks.
- Lighting: realtime sun with probes or APV; no lightmaps on streamed procedural content.
- Saves: store world deltas (changed or destroyed objects by stable id), not the whole world.
