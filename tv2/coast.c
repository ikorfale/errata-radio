// Longwave. Coordinates in a 1280 x 720 gate with 12 px of overscan.
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define W 1304
#define H 744
#define SEA 435
#define LX 960
#define LY 227
#define PI 3.14159265f
typedef struct {
    float r, g, b;
} RGB;
typedef struct {
    uint8_t r, g, b, a;
} Paint;
typedef struct {
    RGB c;
    float cloud;
} Sky;
static inline RGB rgb(float r, float g, float b) { return (RGB){r, g, b}; }
static inline RGB add(RGB a, RGB b) { return rgb(a.r + b.r, a.g + b.g, a.b + b.b); }
static inline RGB mul(RGB a, float k) { return rgb(a.r * k, a.g * k, a.b * k); }
static inline RGB tint(RGB a, RGB b) { return rgb(a.r * b.r, a.g * b.g, a.b * b.b); }
static inline float sat(float x) { return fminf(1, fmaxf(0, x)); }
static inline float mix(float a, float b, float k) { return a + (b - a) * k; }
static inline RGB blend(RGB a, RGB b, float k) { return add(mul(a, 1 - k), mul(b, k)); }
static inline float sq(float x) { return x * x; }
static inline float smooth(float x) {
    x = sat(x);
    return x * x * (3 - 2 * x);
}
static inline float step(float a, float b, float x) { return smooth((x - a) / (b - a)); }
static inline float bell(float x) {
    float q = 1 / (1 + x * x);
    return q * q;
}
static float grid[512][512];
static inline float noise(float x, float y) {
    int i = floorf(x), j = floorf(y);
    float u = x - i, v = y - j;
    u = u * u * (3 - 2 * u);
    v = v * v * (3 - 2 * v);
    float *a = grid[j & 511], *b = grid[(j + 1) & 511];
    int l = i & 511, r = (i + 1) & 511;
    return mix(mix(a[l], a[r], u), mix(b[l], b[r], u), v);
}
// The same noise for a whole row at once: plain arrays, so the compiler can use SIMD.
static void noiseRow(const float *restrict x, const float *restrict y, float *restrict out) {
    const float *g = &grid[0][0];
    #pragma omp simd
    for (int k = 0; k < W; k++) {
        float fx = floorf(x[k]), fy = floorf(y[k]);
        int i = (int)fx, j = (int)fy;
        float u = x[k] - fx, v = y[k] - fy;
        u = u * u * (3 - 2 * u);
        v = v * v * (3 - 2 * v);
        int a = (j & 511) * 512, b = ((j + 1) & 511) * 512, l = i & 511, r = (i + 1) & 511;
        float top = g[a + l] + (g[a + r] - g[a + l]) * u, low = g[b + l] + (g[b + r] - g[b + l]) * u;
        out[k] = top + (low - top) * v;
    }
}
static float fbm(float x, float y, int n) {
    float a = .53f, s = 0;
    for (int i = 0; i < n; i++) {
        s += a * noise(x, y);
        float z = x * 1.72f - y * 1.13f;
        y = x * 1.13f + y * 1.72f + 23;
        x = z;
        a *= .53f;
    }
    return s;
}
static uint32_t seed;
static float rand1(void) {
    seed ^= seed << 13;
    seed ^= seed >> 17;
    seed ^= seed << 5;
    return (seed >> 8) / 16777216.f;
}
void init(void) {
    seed = 42315;
    for (int y = 0; y < 512; y++)
        for (int x = 0; x < 512; x++)
            grid[y][x] = rand1() * 2 - 1;
}

// Clear sky radiance anchors by solar elevation. Interpolate optical depth
// towards the horizon and add forward scattering around each illuminant.
typedef struct {
    float h;
    RGB zenith, horizon, cloud, lit;
} Air;
static const Air air[] = {{-90, {4, 9, 25}, {48, 82, 110}, {10, 19, 38}, {64, 85, 113}},
                          {-19, {6, 11, 31}, {54, 83, 115}, {14, 21, 41}, {79, 89, 121}},
                          {-11, {14, 22, 55}, {135, 111, 145}, {38, 34, 72}, {156, 109, 155}},
                          {-6, {29, 43, 91}, {252, 134, 99}, {67, 49, 95}, {255, 132, 128}},
                          {-2, {44, 68, 115}, {255, 137, 87}, {86, 66, 102}, {255, 154, 103}},
                          {2, {48, 88, 138}, {255, 171, 99}, {111, 85, 107}, {255, 186, 115}},
                          {9, {53, 113, 167}, {255, 218, 170}, {133, 127, 148}, {255, 220, 166}},
                          {26, {35, 109, 173}, {210, 231, 236}, {125, 151, 179}, {255, 246, 221}},
                          {91, {21, 94, 159}, {180, 222, 238}, {117, 152, 180}, {255, 255, 247}}};
static Air atmosphere(float h) {
    int i = 1;
    while (air[i].h < h)
        i++;
    Air a = air[i - 1], b = air[i];
    float f = step(a.h, b.h, h);
    return (Air){h, blend(a.zenith, b.zenith, f), blend(a.horizon, b.horizon, f), blend(a.cloud, b.cloud, f),
                 blend(a.lit, b.lit, f)};
}
static float clouds(float u, float v) {
    float w = fbm(u * .83f + 13, v * .8f, 3);
    return fbm(u + .48f * w, v + .37f * w, 7) + .15f * w;
}
static float galaxy(float x, float y, float tilt) {
    float d = (x + tilt * y - 697) / 116;
    float n = fbm(x * .014f, y * .014f, 7);
    return bell(d * .59f + n * .6f) * (.27f + .51f * n + .48f * fbm(x * .053f, y * .053f, 5)) +
           .21f * bell(1.7f * d + .8f * n) - .29f * bell(5 * d + 1.6f * n + .6f);
}
void sky(Sky *out, const float *p) {
    float sx = p[0], alt = p[1], mx = p[2], ma = p[3], phase = p[4], side = p[5];
    float wind = p[6], tilt = p[7], aurora = p[8], rain = p[9], time = p[10];
    float sy = SEA - alt * 6.6f, my = SEA - ma * 6.6f;
    Air a = atmosphere(alt);
    float night = step(-3, -16, alt), sun = step(-9, 2, alt), gold = step(23, 1, alt);
    float moon = step(-5, 4, ma) * night;
    for (int y = 0; y < SEA; y++) {
        float h = SEA - y, depth = 1 / (h + 38), fade = step(0, 104, h);
        float scatter = (expf(-h * .006f) - .0735f) / .9265f;
        RGB base = blend(a.zenith, a.horizon, sat(scatter));
        float v = 490 * depth;
        for (int x = 0; x < W; x++) {
            float dx = x - sx, dy = y - sy, r = sqrtf(dx * dx + dy * dy);
            float dxm = x - mx, dym = y - my, rm = sqrtf(dxm * dxm + dym * dym);
            RGB c = base;
            float mie = bell(r / 440) * (.34f + .25f * gold) + .46f * bell(r / 135);
            c = blend(c, rgb(255, 219, 168), sat(mie * step(-13, 2, alt)));
            c = add(c, mul(rgb(125, 45, 19), gold * bell(dx / 375) * bell(h / 128) * step(-15, -4, alt)));
            c = add(c, mul(rgb(174, 115, 53), sun * (.23f * bell(r / 85) + .53f * bell(r / 32))));
            c = blend(c, rgb(372, 343, 280), step(16.7f, 15.4f, r));
            if (night > 0) {
                float dust = galaxy(x, y, tilt);
                c = add(c, mul(rgb(66, 78, 111), fmaxf(-.07f, dust) * night * fade));
                c = add(c, mul(rgb(76, 60, 55), sq(fmaxf(dust, 0)) * night * fade));
                if (aurora > 0) {
                    float q = x * .007f + time * .013f;
                    float curve =
                        192 + 43 * sinf(q * .87f) + 23 * sinf(q * 1.51f + 2) + 8 * noise(q * 3, wind);
                    float k = (curve - y) / 95;
                    float ray = step(-.13f, .06f, k) * expf(-1.6f * fabsf(k)) *
                                (.79f + .23f * noise(q * 21, wind) + .21f * noise(q * 63, wind));
                    c = add(c, mul(blend(rgb(29, 152, 113), rgb(77, 42, 128), sat(k)),
                                   ray * aurora * night * (.64f + .31f * cosf(q))));
                }
            }
            c = add(c, mul(rgb(105, 138, 178),
                           moon * (.12f + .88f * phase) * (.52f * bell(rm / 106) + .7f * bell(rm / 29))));
            if (rm < 17 && night > 0) {
                float z = sqrtf(fmaxf(0, 256 - rm * rm)), cosine = 2 * phase - 1;
                float light = step(-.6f, .6f, side * dxm * sqrtf(fmaxf(0, 1 - sq(cosine))) + z * cosine);
                RGB disc = blend(rgb(42, 57, 79), rgb(251, 249, 218), light);
                c = blend(c, mul(disc, 1 + .091f * fbm(dxm * .24f, dym * .24f, 4)),
                          step(16.7f, 15.4f, rm) * night);
            }
            // Two cloud decks, projected onto planes. Probe density towards
            // the light at two distances for scalloped edges and deep shade.
            float u = (x - 640) * depth * .98f + wind;
            float high = fbm(u * .59f + wind * .18f, v * 3.1f + 89, 6);
            c = blend(c, a.lit, step(.02f, .69f, high) * .38f * fade);
            float f = clouds(u, v + wind * .19f) + rain * .36f;
            float cover = step(.02f, .24f, f) * step(1, 39, h);
            if (cover > 0) {
                float du = (sx - x) * depth * .039f;
                float a1 = clouds(u + du * .37f, v + wind * .19f + .038f);
                float a2 = clouds(u + du, v + wind * .19f + .145f);
                float light =
                    sat(.49f + .95f * (f - a2) + 1.4f * (f - a1) - .62f * f + step(.35f, .04f, f) * .32f);
                RGB cl = blend(a.cloud, a.lit, light);
                cl =
                    add(cl, mul(rgb(132, 86, 42), sun * bell(r / 270) * (.28f + .94f * step(.38f, .06f, f))));
                cl = blend(cl, a.horizon, .62f * bell(h / 61));
                cl = blend(cl, rgb(23, 38, 57), .48f * rain);
                c = blend(c, cl, cover * (.84f + .15f * step(.18f, .39f, f)));
            }
            out[y * W + x] = (Sky){c, cover};
        }
    }
    // A stellar core occupies a fraction of a pixel. Splat with subpixel
    // weights, rare halos, and attenuation by foreground cloud and haze.
    if (night > 0) {
        seed = 4779;
        for (int i = 0; i < 8900; i++) {
            float y = rand1() * SEA;
            float x = i < 4400 ? rand1() * W : 697 - tilt * y + (rand1() + rand1() - 1) * 224;
            float s = rand1(), l = (22 + 175 * powf(s, 7)) * night * step(SEA, SEA - 150, y);
            float color = rand1();
            if (x < 4 || x > W - 5 || y < 4 || y > SEA - 5 || sq(x - mx) + sq(y - my) < 290)
                continue;
            int k = s > .98f ? 4 : 1;
            for (int j = (int)y - k; j <= (int)y + k; j++)
                for (int m = (int)x - k; m <= (int)x + k; m++) {
                    Sky *a = out + j * W + m;
                    float r = sq(m - x) + sq(j - y);
                    float power =
                        expf(-r * (k == 1 ? 2.45f : 1.04f)) + (k == 4 ? .17f * bell(sqrtf(r) / 2) : 0);
                    a->c = add(a->c, mul(rgb(.81f + .25f * color, .93f, 1.14f - .24f * color),
                                         l * power * (1 - a->cloud)));
                }
        }
    }
}

static RGB pixels[H][W];
static RGB line[W];
static inline RGB paint(Paint p) { return rgb(p.r, p.g, p.b); }
static inline RGB skyAt(const Sky *a, const Sky *b, int i, float f) { return blend(a[i].c, b[i].c, f); }
static void ocean(const Sky *a, const Sky *b, const Paint *land, const uint8_t *foam, double t, float f,
                  float sx, float alt, float moon, float day, float sweep, float lamp) {
    float sun = step(-2, 1, alt), gold = step(32, 3, alt);
    RGB deep = blend(rgb(4, 17, 31), rgb(7, 66, 85), day);
    RGB sparkle = blend(rgb(140, 193, 245), blend(rgb(255, 249, 220), rgb(255, 173, 85), gold), sun);
    float power = sun * (1 - .82f * step(25, 60, alt)) + moon * .81f;
    float beamX = LX + sweep * 560;
    // Keep fractional phase precision even after weeks of continuous uptime.
    float p0 = fmod(t * .095, 512), p1 = fmod(t * .48, 512), p2 = fmod(t * .17, 512), p3 = fmod(t * .76, 512);
    float p4 = fmod(t * .33, 512), p5 = fmod(t * 1.21, 512), p6 = fmod(t * .41, 512),
          p7 = fmod(t * 1.71, 512);
    #pragma omp parallel for schedule(dynamic, 8)
    for (int y = SEA; y < H; y++) {
        float d = (y - SEA) / 308.f, z = 1 / (.21f + d), v = 38 * z;
        float scale = z * .018f, widen = 32 + d * 124;
        float haze = step(.16f, 0, d), fresnel = .3f + .55f * sq(1 - d);
        float A0[W], A1[W], A2[W], C[W], X[W], Y[W];
        // Each pass feeds the next, so the row is computed octave by octave.
        for (int x = 0; x < W; x++) {
            X[x] = (x - 640) * scale * .42f + p0;
            Y[x] = v * .65f + p1;
        }
        noiseRow(X, Y, A0);
        for (int x = 0; x < W; x++) {
            X[x] = (x - 640) * scale * .92f - p2;
            Y[x] = v * 1.52f + p3 + .48f * A0[x];
        }
        noiseRow(X, Y, A1);
        for (int x = 0; x < W; x++) {
            X[x] = (x - 640) * scale * 2.35f + p4;
            Y[x] = v * 3.35f + .66f * A1[x] + p5;
        }
        noiseRow(X, Y, A2);
        for (int x = 0; x < W; x++) {
            X[x] = 5.1f * (x - 640) * scale - p6;
            Y[x] = 7.2f * v + p7 + A2[x];
        }
        noiseRow(X, Y, C);
        float S[W], R[W], G[W], B[W];
        int RX[W], I[W];
        #pragma omp simd
        for (int x = 0; x < W; x++) {
            S[x] = .36f * A0[x] + .44f * A1[x] + .38f * A2[x] + .24f * C[x];
            RX[x] = fminf(W - 1, fmaxf(0, x + (A0[x] + A2[x]) * widen * .62f));
            int ry = SEA - 1 - (int)fminf(SEA - 1, fabsf(334 * d - S[x] * (160 + 210 * d)));
            I[x] = ry * W + RX[x];
        }
        // The reflected ray jumps between sky rows, so nearly every read misses the cache: ask for it early.
        for (int x = 0; x < W; x++) {
            int next = I[x + 24 < W ? x + 24 : W - 1];
            __builtin_prefetch(a + next);
            __builtin_prefetch(b + next);
            RGB c = skyAt(a, b, I[x], f);
            R[x] = c.r;
            G[x] = c.g;
            B[x] = c.b;
        }
        float K[W], LP[W];
        #pragma omp simd
        for (int x = 0; x < W; x++) {
            float k = (x - sx + A2[x] * widen * .42f) / widen;
            float spec = step(.44f, .98f, S[x] + .23f * C[x] + .14f * A1[x] + .14f * haze);
            K[x] = power * (.22f * bell(k * .66f) + spec * 1.34f * bell(k * 1.25f));
            float glint = step(.09f, .76f, S[x] + .17f * C[x]);
            float lampPath = bell((x - LX + 21 * A1[x] + 32 * A2[x]) / (17 + 54 * d));
            float scan = bell((x - beamX + 34 * A2[x]) / (86 + 215 * d));
            LP[x] = (1 - day) * (lampPath * (.13f + glint * 1.33f) * lamp +
                                 scan * (.05f + .48f * glint) * bell((d - .41f) / .46f));
        }
        #pragma omp simd
        for (int x = 0; x < W; x++) {
            float q = sat(fresnel + S[x] * .81f) * .91f, m = .76f + .23f * S[x] + .09f * A1[x];
            float h = haze * (.41f + .16f * A2[x]);
            R[x] = mix(mix(deep.r, R[x], q) * m, line[x].r, h) + sparkle.r * K[x] + 255 * LP[x];
            G[x] = mix(mix(deep.g, G[x], q) * m, line[x].g, h) + sparkle.g * K[x] + 169 * LP[x];
            B[x] = mix(mix(deep.b, B[x], q) * m, line[x].b, h) + sparkle.b * K[x] + 72 * LP[x];
        }
        for (int x = 0; x < W; x++)
            pixels[y][x] = rgb(R[x], G[x], B[x]);
        for (int x = 621; x < W; x++) {
            // Dark, broken reflections below the headland.
            RGB c = pixels[y][x];
            int iy = SEA + 108 - (y - SEA) + (int)(S[x] * 69);
            if (iy >= 0 && iy < H && land[iy * W + RX[x]].a > 128)
                c = mul(c, .51f + .45f * d);
            float shore = foam[y * W + x] / 255.f;
            float surf = step(.26f, .72f, shore * .73f + S[x] * .44f + .32f * C[x] + .22f * A2[x]);
            pixels[y][x] = blend(c, blend(rgb(89, 130, 153), rgb(238, 247, 233), day),
                                 (.24f * shore + surf * .7f) * sat(shore * 5));
        }
    }
}

void frame(const Sky *a, const Sky *b, const Paint *land, const uint8_t *foam, double t, const float *p) {
    float f = p[0], alt = p[1], mx = p[2], moon = p[3], music = p[4], angle = p[5], rain = p[6];
    float day = step(-8, 9, alt), gold = step(27, 0, alt);
    float sweep = sinf(angle), facing = .5f + .5f * cosf(angle);
    float lamp = (.49f + .71f * sq(sq(facing))) * music;
    float beam = (1 - day) * music * step(0, .27f, fabsf(sweep)) * (.55f + .45f * facing);
    #pragma omp parallel for schedule(dynamic, 16)
    for (int y = 0; y < SEA; y++) {
        for (int x = 0; x < W; x++) {
            int i = y * W + x;
            RGB c = skyAt(a, b, i, f);
            if (beam > 0 && (x - LX) * sweep > 0) {
                float d = (x - LX) / sweep;
                float width = 5 + d * .133f;
                float ray = (y - LY - .042f * d * cosf(angle)) / width;
                float cloud = mix(a[i].cloud, b[i].cloud, f);
                float lit =
                    step(1.14f, .29f, fabsf(ray)) + .26f * bell(ray * .61f) + cloud * .53f * bell(ray * .69f);
                c = add(c, mul(rgb(240, 185, 109), beam * lit * bell(d / 708) * .57f));
            }
            pixels[y][x] = c;
        }
    }
    memcpy(line, pixels[SEA - 1], sizeof(line));
    ocean(a, b, land, foam, t, f, alt > -3 ? p[7] : mx, alt, moon, day, sweep, lamp);
    RGB tintDay = blend(rgb(1, 1, 1), rgb(1.09f, .77f, .58f), gold);
    RGB light = blend(rgb(.17f, .24f, .36f), tintDay, .13f * step(-13, 0, alt) + .87f * day);
    #pragma omp parallel for schedule(dynamic, 16)
    for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++) {
            RGB c = pixels[y][x];
            Paint q = land[y * W + x];
            if (q.a) {
                RGB rock = tint(paint(q), light);
                if (q.r >= 249 && q.b < 130)
                    rock = mul(paint(q), .95f - .29f * day);
                c = blend(c, rock, q.a / 255.f);
            }
            if (x > LX - 234 && abs(y - LY) < 216) {
                float d2 = sq(x - LX) + sq(y - LY);
                float k = 1 / (1 + d2 * .00074f);
                float glow = (.54f * k + 1.24f / (1 + d2 * .008f) + 1.55f / (1 + d2 * .04f)) * lamp;
                glow += .52f * bell((y - LY) * .63f) * bell((x - LX) / 58) * sq(sq(facing));
                c = add(c, mul(rgb(255, 177, 76), glow * (1 - .95f * day) * step(45000, 22000, d2)));
            }
            if (y > 491 && x < 660) {
                float shade = step(490, 605, y) * step(660, 310, x);
                c = blend(c, rgb(4, 14, 26), shade * .48f);
            }
            float bottom = step(483, 740, y);
            float edge = sq((x - 650) / 680.f) + sq((y - 403) / 452.f);
            float grade = (1 - .105f * edge) * mix(1, .39f, bottom) * (.95f + .05f * music);
            c = blend(c, rgb(26, 53, 76), rain * .16f);   // no "if (rain > 0)": the branch kept this loop scalar, +55 ms a frame
            pixels[y][x] = mul(c, grade);
        }
}
static void point(float x, float y, float r, RGB col) {
    int n = (int)(r * 2) + 1;
    for (int j = (int)y - n; j <= y + n; j++)
        if (j >= 0 && j < H)
            for (int i = (int)x - n; i <= x + n; i++)
                if (i >= 0 && i < W) {
                    float a = 1 / (1 + (sq(j - y) + sq(i - x)) / (r * r));
                    pixels[j][i] = add(pixels[j][i], mul(col, a * a));
                }
}
static void ring(float x, float y, float r, float k, RGB col) {
    for (int j = (int)(y - r * k - 2); j < y + r * k + 2; j++)
        if (j >= SEA && j < H)
            for (int i = (int)(x - r - 3); i < x + r + 3; i++)
                if (i >= 0 && i < W) {
                    float d = sqrtf(sq(i - x) + sq((j - y) / k)) - r;
                    pixels[j][i] = add(pixels[j][i], mul(col, bell(d * .43f)));
                }
}
void events(double time, float night, float dawn, float rain, const float *notes, int n) {
    RGB gold = rgb(255, 186, 81);
    for (int house = 0; house < 2; house++) {
        float x = 1025 + 61 * house, y = 368 + 6 * house;
        for (int i = 0; i < 3; i++)
            point(x + 9 + i * 16, y, 8, mul(gold, night * .21f));
    }
    double cycle = floor(time / 413);
    float u = (time - cycle * 413) / 413;
    if (night > 0 && u < .42f) {
        float x = 48 + u * 1510;
        float f = night * step(0, .04f, u) * step(.42f, .38f, u);
        point(x, SEA - 4, 1.56f, mul(gold, f));
        point(x + 6, SEA - 5, 1.22f, mul(rgb(212, 39, 22), f));
        point(x + 12, SEA - 4, 1.27f, mul(gold, f));
        point(x + 1, SEA + 3, 2.7f, mul(gold, f * .27f));
    }
    double slot = floor(time / 97);
    float age = time - slot * 97 - 35 * (1 + sin(slot * 71.7));
    if (night > 0 && age > 0 && age < 1.6f) {
        float x = 477 + 354 * sin(slot * 17) + age * 179, y = 32 + 61 * (1 + cos(slot * 47)) + age * 104;
        for (int i = 0; i < 80; i++)
            point(x - i, y - i * .58f, 1.24f,
                  mul(rgb(139, 182, 239),
                      night * step(0, .44f, age) * step(1.6f, .68f, age) * sq(1 - i / 80.f)));
    }
    if (dawn > 0) {
        float h = fmod(time, 266);
        if (h < 77)
            for (int i = 0; i < 7; i++) {
                float x = h * 22 - 47 * i - 50,
                      y = 286 + 31 * sinf(i * 4.3f) + 21 * sinf(h * .29f + i * .53f);
                float wing = 3.7f * sinf(h * 4.6f + i);
                for (int j = -7; j <= 7; j++) {
                    float r = abs(j) / 7.f;
                    float yy = y - r * wing - 1.6f * sinf(PI * r);
                    point(x + j, yy, .91f, mul(rgb(-93, -89, -80), dawn * (1 - r * .6f)));
                }
            }
    }
    if (rain > .001f)
        for (int i = 0; i < 590; i++) {
            // Decorrelate position and speed to avoid rows of parallel drops.
            const float *randoms = grid[i / 128] + (i % 128) * 4;
            float speed = 589 + randoms[2] * 197;
            float y = fmod(randoms[0] * H + time * speed, H);
            float x = fmod(randoms[1] * W - time * speed * .145, W) + W;
            if (x >= W)
                x -= W;
            for (int j = 0; j < 12; j++)
                point(x - j * .145f, y + j, .88f,
                      mul(rgb(20, 25, 30), rain * (.8f + .38f * randoms[2]) * sinf(PI * j / 12)));
            if (i < 110) {
                float v = fmod(time * 1.51 + randoms[3], 1);
                float cy = SEA + 33 + 123 * (1 + randoms[1]);
                float cx = fmod(randoms[0] * W + floor(time * 1.51 + randoms[3]) * 253.1, W);
                if (cx < 755 || cy > 546)
                    ring(cx, cy, 2 + v * 16, .23f, mul(rgb(55, 74, 92), rain * sq(1 - v)));
            }
        }
    for (int i = 0; i < n; i++, notes += 3) {
        float age = notes[0], x = 43 + 1218 * notes[1], y = SEA + 79 + 138 * (1 - notes[2]);
        if (x > 731)
            y = fmaxf(y, 568 + 64 * (1 - notes[2]));
        float fall = sat(age / 1.36f);
        float cy = y - 306 * (1 - fall * fall);
        float f = step(0, .41f, age) * step(3, 1.36f, age);
        point(x, cy, 13, mul(gold, f * .47f));
        point(x, cy, 2.7f, mul(rgb(255, 229, 136), f * 2));
        if (age < 1.36f) {
            for (int j = 1; j < 29; j++)
                point(x, cy - j, 1.27f, mul(gold, sq(1 - j / 29.f) * f * .49f));
        } else {
            float s = age - 1.36f;
            for (int k = 0; k < 3; k++) {
                float a = s - k * .46f;
                if (a > 0)
                    ring(x, y, 3 + 34 * a, .16f + .00046f * (y - SEA), mul(gold, sq(sat(1 - a / 5)) * .86f));
            }
        }
    }
}
static inline uint8_t byte(float x) { return fminf(255, fmaxf(0, x + .5f)); }
void output(uint8_t *buf, int w, int h, float dx, float dy) {
    #pragma omp parallel for schedule(dynamic, 16)
    for (int j = 0; j < h; j++) {
        uint8_t *row = buf + (size_t)j * w * 3;
        float y = (j + .5f) * (720.f / h) + 11.5f + dy;
        int iy = (int)y;
        for (int i = 0; i < w; i++) {
            float x = (i + .5f) * (1280.f / w) + 11.5f + dx;
            int ix = (int)x;
            RGB a = blend(pixels[iy][ix], pixels[iy][ix + 1], x - ix);
            RGB b = blend(pixels[iy + 1][ix], pixels[iy + 1][ix + 1], x - ix);
            RGB c = blend(a, b, y - iy);
            *row++ = byte(c.r);
            *row++ = byte(c.g);
            *row++ = byte(c.b);
        }
    }
}
