/* The two matrix functions that run a few hundred times per picture. All matrices here have 0 0 0 1 in the last column. */
#include "game.h"

void fast_mtxf_mul(Mat4 dest, Mat4 a, Mat4 b) {
    f32 b00 = b[0][0], b01 = b[0][1], b02 = b[0][2], b10 = b[1][0], b11 = b[1][1], b12 = b[1][2], b20 = b[2][0], b21 = b[2][1], b22 = b[2][2];
    f32 tx = b[3][0], ty = b[3][1], tz = b[3][2];
    s32 i;
    for (i = 0; i < 4; i++) {
        f32 x = a[i][0], y = a[i][1], z = a[i][2];
        f32 p = x * b00 + y * b10 + z * b20, q = x * b01 + y * b11 + z * b21, r = x * b02 + y * b12 + z * b22;
        if (i == 3) p += tx, q += ty, r += tz;
        dest[i][0] = p;
        dest[i][1] = q;
        dest[i][2] = r;
        ((u32 *) dest[i])[3] = i == 3 ? 0x3F800000 : 0;
    }
}

void fast_mtxf_to_mtx(Mtx *dest, Mat4 src) {
    u32 *hi = (u32 *) dest;
    const f32 *m = src[0];
    s32 i;
    for (i = 0; i < 4; i++, hi += 2, m += 4) {
        f32 x = m[0], y = m[1], z = m[2];
        s32 a, b, c;
        if (i == 3) { /* too far for the format: at its edge */
            x = x > 32000 ? 32000 : x < -32000 ? -32000 : x;
            y = y > 32000 ? 32000 : y < -32000 ? -32000 : y;
            z = z > 32000 ? 32000 : z < -32000 ? -32000 : z;
        }
        a = x * 65536.0f;
        b = y * 65536.0f;
        c = z * 65536.0f;
        hi[0] = (a & 0xFFFF0000) | (u32) b >> 16;
        hi[1] = (c & 0xFFFF0000) | (i == 3);
        hi[8] = a << 16 | (b & 0xFFFF);
        hi[9] = c << 16;
    }
}