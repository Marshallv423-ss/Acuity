float2 AcuityBlockPS(float4 position : SV_Position, float2 uv : TEXCOORD0) : SV_Target
{
    int2 origin = int2(position.xy) * 8;
    float2 sum = float2(0.0, 0.0);
    int column = 1; // rows 1, 3, 5, 7 at columns 1, 6, 3, 4 (no lattice)
    [unroll] for (int row = 1; row < 8; row += 2)
    {
        int2 pix = origin + int2(column, row);
        column = row == 1 ? 6 : (row == 3 ? 3 : 4);
        float inside = (pix.x <= _ACUITY_LAST_PIXEL.x && pix.y <= _ACUITY_LAST_PIXEL.y) ? 1.0 : 0.0;
        float c = AcuityCue(_ACUITY_FETCH(0, 0));
        sum += inside * (AcuityOverlap(AcuityCue(_ACUITY_FETCH(-1, 0)), c, AcuityCue(_ACUITY_FETCH(1, 0))) +
                         AcuityOverlap(AcuityCue(_ACUITY_FETCH(0, -1)), c, AcuityCue(_ACUITY_FETCH(0, 1))));
    }
    return sum;
}
