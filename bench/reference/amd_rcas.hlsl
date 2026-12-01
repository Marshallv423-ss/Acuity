// Calls the FSR 1 RCAS SDK directly. Denoise is an SDK compile-time option.
#define A_GPU 1
#define A_HLSL 1
#define FSR_RCAS_F 1
#define FSR_RCAS_PASSTHROUGH_ALPHA 1
#include "../ext/fsr1/ffx-fsr/ffx_a.h"

Texture2D<float4> Source : register(t0);
cbuffer Parameters : register(b0)
{
    float Stops;
    int Width;
    int Height;
};

AF4 FsrRcasLoadF(ASU2 p)
{
    return Source.Load(int3(clamp(p, int2(0, 0), int2(Width - 1, Height - 1)), 0));
}

void FsrRcasInputF(inout AF1 r, inout AF1 g, inout AF1 b) {}

#include "../ext/fsr1/ffx-fsr/ffx_fsr1.h"

float4 main(float4 position : SV_Position) : SV_Target
{
    AU4 config;
    FsrRcasCon(config, Stops);
    float4 output;
    FsrRcasF(output.r, output.g, output.b, output.a, uint2(position.xy), config);
    return saturate(output);
}
