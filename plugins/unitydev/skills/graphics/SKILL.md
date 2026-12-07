---
name: graphics
description: Unity rendering: URP/HDRP/Built-in, Shader Graph, HLSL, compute, lighting/baking, post-processing, renderer features.
argument-hint: [rendering task]
---
# Graphics and rendering

Task (when run as a command): $ARGUMENTS
With a task: find the relevant shaders, materials, volumes and pipeline assets with Grep (never read textures or binary files), change the minimum, and report the visual effect and its performance cost. Visual results must be checked in the Editor: say so.

## Pipeline first
Read the pipeline from the session header. Built-in surface shaders don't run in URP/HDRP; URP and HDRP shaders are not interchangeable. Never switch pipelines unless asked.

## URP
- HLSL shaders: `HLSLPROGRAM`, include `Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl` (and `Lighting.hlsl`), `TEXTURE2D`/`SAMPLER`/`SAMPLE_TEXTURE2D`, `TransformObjectToHClip`; tags `"RenderPipeline"="UniversalPipeline"` and `"LightMode"="UniversalForward"`; add ShadowCaster/DepthOnly/DepthNormals passes when the object must cast shadows or appear in depth.
- SRP Batcher: every material property inside `CBUFFER_START(UnityPerMaterial)`, same layout in all passes. MaterialPropertyBlocks break SRP batching.
- Unity 6 URP: renderer features use Render Graph (`RecordRenderGraph`); `Execute` only works in Compatibility Mode. Forward+ removes the per-object light limit; GPU Resident Drawer needs Forward+.
- Post-processing: Volume framework (global/local volumes with profiles); the camera needs Post Processing enabled.
- Per-platform quality: separate URP assets per Quality level.

## HDRP
Physical light units (lux, EV100), Volumes for sky, fog and exposure, Custom Passes for effects. High baseline cost: not for mobile.

## Shader Graph vs HLSL
Shader Graph for artist-tweakable materials (Custom Function nodes for small HLSL); hand-written HLSL for special passes or full control. Prefer `shader_feature_local` over `multi_compile`; keep keywords and variants few.

## Compute shaders
`[numthreads(8,8,1)]` for 2D work or 64 for 1D; dispatch `ceil(count / threads)`; `GraphicsBuffer` (or `ComputeBuffer`) released in OnDestroy; check `SystemInfo.supportsComputeShaders` (WebGL2 has none); read back with `AsyncGPUReadback`, never synchronously per frame.

## Lighting
- Static geometry: baked or mixed lights (Shadowmask, Baked Indirect, Subtractive), Light Probes for dynamic objects, baked Reflection Probes; Unity 6 adds Adaptive Probe Volumes (URP/HDRP).
- Realtime cost: few shadow-casting lights, tuned shadow distance and cascades, correct static flags; Progressive GPU lightmapper for faster bakes.
- Open worlds: avoid huge lightmaps; prefer realtime sun with probes/APV.

## Debugging
Frame Debugger (draw order, batching breaks), Rendering Debugger (overdraw, lighting), RenderDoc for GPU captures. Quote draw-call/SetPass counts when optimizing.

Shader and renderer-feature templates (load only when writing one): `${CLAUDE_SKILL_DIR}/references/urp-templates.md`
