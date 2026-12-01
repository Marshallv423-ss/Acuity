float2 AcuityBlockPS(float4 position : SV_Position, float2 uv : TEXCOORD0) : SV_Target
{
    int2 origin = int2(position.xy) * 8;
    float2 sum = float2(0.0, 0.0);
    int column = 0; // (5 * row) mod 8: columns 0, 5, 2, 7, 4, 1, 6, 3
    [unroll] for (int row = 0; row < 8; row++)
    {
        int2 pix = origin + int2(column, row);
        column = column >= 3 ? column - 3 : column + 5;
        [branch] if (pix.x <= _ACUITY_LAST_PIXEL.x && pix.y <= _ACUITY_LAST_PIXEL.y)
        {
            float c = AcuityCue(_ACUITY_FETCH(0, 0));
            sum += AcuityOverlap(AcuityCue(_ACUITY_FETCH(-1, 0)), c, AcuityCue(_ACUITY_FETCH(1, 0))) +
                   AcuityOverlap(AcuityCue(_ACUITY_FETCH(0, -1)), c, AcuityCue(_ACUITY_FETCH(0, 1)));
        }
    }
    return sum;
}
