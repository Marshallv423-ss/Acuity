float AcuityScale(int2 pix)
{
    float2 u = (float2(pix) + 0.5) / 64.0 - 0.5;
    float2 base = floor(u);
    float2 f = u - base;
    int2 i0 = clamp(int2(base), int2(0, 0), int2(_ACUITY_CELLS_X - 1, _ACUITY_CELLS_Y - 1));
    int2 i1 = clamp(int2(base) + 1, int2(0, 0), int2(_ACUITY_CELLS_X - 1, _ACUITY_CELLS_Y - 1));
    float top = lerp(tex2Dfetch(AcuityCells, int2(i0.x, i0.y)).x, tex2Dfetch(AcuityCells, int2(i1.x, i0.y)).x, f.x);
    float bottom = lerp(tex2Dfetch(AcuityCells, int2(i0.x, i1.y)).x, tex2Dfetch(AcuityCells, int2(i1.x, i1.y)).x, f.x);
    return lerp(top, bottom, f.y);
}
