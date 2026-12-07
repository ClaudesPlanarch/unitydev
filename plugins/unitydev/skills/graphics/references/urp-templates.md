# URP templates (Unity 6 / URP 17). Verify against the URP samples of the installed version (Package Manager > URP > Samples).

## Unlit SRP-Batcher-compatible shader
```hlsl
Shader "Custom/UnlitTint"
{
    Properties { _BaseMap ("Base Map", 2D) = "white" {} _BaseColor ("Color", Color) = (1,1,1,1) }
    SubShader
    {
        Tags { "RenderType"="Opaque" "RenderPipeline"="UniversalPipeline" "Queue"="Geometry" }
        Pass
        {
            Name "Forward"
            Tags { "LightMode"="UniversalForward" }
            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_instancing
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            TEXTURE2D(_BaseMap); SAMPLER(sampler_BaseMap);
            CBUFFER_START(UnityPerMaterial)
                float4 _BaseMap_ST;
                half4 _BaseColor;
            CBUFFER_END

            struct Attributes { float4 positionOS : POSITION; float2 uv : TEXCOORD0; UNITY_VERTEX_INPUT_INSTANCE_ID };
            struct Varyings  { float4 positionHCS : SV_POSITION; float2 uv : TEXCOORD0; UNITY_VERTEX_INPUT_INSTANCE_ID };

            Varyings vert (Attributes v)
            {
                Varyings o;
                UNITY_SETUP_INSTANCE_ID(v);
                UNITY_TRANSFER_INSTANCE_ID(v, o);
                o.positionHCS = TransformObjectToHClip(v.positionOS.xyz);
                o.uv = TRANSFORM_TEX(v.uv, _BaseMap);
                return o;
            }

            half4 frag (Varyings i) : SV_Target
            {
                return SAMPLE_TEXTURE2D(_BaseMap, sampler_BaseMap, i.uv) * _BaseColor;
            }
            ENDHLSL
        }
    }
}
```
Lit variants: include `Lighting.hlsl`, use `GetMainLight()` / `GetAdditionalLightsCount()`, add `#pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE` and a ShadowCaster pass (copy from URP `Lit.shader` of the same version).

## Full-screen material pass with Render Graph (Unity 6)
```csharp
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.RenderGraphModule;
using UnityEngine.Rendering.RenderGraphModule.Util;
using UnityEngine.Rendering.Universal;

public class FullscreenTintFeature : ScriptableRendererFeature
{
    [SerializeField] Material material;
    [SerializeField] RenderPassEvent passEvent = RenderPassEvent.BeforeRenderingPostProcessing;
    TintPass pass;

    public override void Create() => pass = new TintPass { renderPassEvent = passEvent };

    public override void AddRenderPasses(ScriptableRenderer renderer, ref RenderingData renderingData)
    {
        if (material == null || renderingData.cameraData.cameraType == CameraType.Preview) return;
        pass.material = material;
        renderer.EnqueuePass(pass);
    }

    class TintPass : ScriptableRenderPass
    {
        public Material material;
        public TintPass() { requiresIntermediateTexture = true; }

        public override void RecordRenderGraph(RenderGraph renderGraph, ContextContainer frameData)
        {
            var resources = frameData.Get<UniversalResourceData>();
            if (resources.isActiveTargetBackBuffer) return;
            TextureHandle source = resources.activeColorTexture;
            TextureDesc desc = renderGraph.GetTextureDesc(source);
            desc.name = "_FullscreenTint";
            desc.clearBuffer = false;
            TextureHandle destination = renderGraph.CreateTexture(desc);
            renderGraph.AddBlitPass(new RenderGraphUtils.BlitMaterialParameters(source, destination, material, 0), "Fullscreen Tint");
            resources.cameraColor = destination;
        }
    }
}
```
Pre-Unity 6 URP (12-16): override `Execute(ScriptableRenderContext, ref RenderingData)` with `CommandBuffer` + `Blitter.BlitCameraTexture` instead.
