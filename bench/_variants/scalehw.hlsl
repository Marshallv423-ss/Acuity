float AcuityScale(int2 pix)
{
    return tex2Dlod(AcuityCellsLinear, float4((float2(pix) + 0.5) / (64.0 * float2(_ACUITY_CELLS_X, _ACUITY_CELLS_Y)), 0.0, 0.0)).x;
}
