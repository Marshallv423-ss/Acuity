float2 AcuityBlockPS(float4 position : SV_Position, float2 uv : TEXCOORD0) : SV_Target
{
    // Dense samples inside the block's top 16x8 window (rows 1-6, columns 1-14), so the triplets never
    // leave one 16x8 memory tile: the pass reads about half of the frame's bytes.
    int2 origin = int2(position.xy) * int2(16, 16);
    float2 sum = float2(0.0, 0.0);
    [unroll] for (int y = 1; y <= 6; y++)
    {
        [unroll] for (int x = 1; x <= 14; x++)
        {
            int2 pix = origin + int2(x, y);
            float inside = (pix.x <= _ACUITY_LAST_PIXEL.x && pix.y <= _ACUITY_LAST_PIXEL.y) ? 1.0 : 0.0;
            float c = AcuityCue(_ACUITY_FETCH(0, 0));
            sum += inside * (AcuityOverlap(AcuityCue(_ACUITY_FETCH(-1, 0)), c, AcuityCue(_ACUITY_FETCH(1, 0))) +
                             AcuityOverlap(AcuityCue(_ACUITY_FETCH(0, -1)), c, AcuityCue(_ACUITY_FETCH(0, 1))));
        }
    }
    return sum;
}
