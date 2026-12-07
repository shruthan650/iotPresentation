// Gerstner wave model shared by the GPU ocean (GLSL generated from the same data) and the CPU
// sampler used for ship bobbing / buoyancy (plan §2 'Ship motion': bobbing samples the SAME waves).
//
// Wave i: direction D (unit, world XZ), wavelength L (m), steepness s (sum < 1 avoids loops).
//   k = 2π/L, c = sqrt(g/k) (deep-water phase speed), a = s/k, f = k(D·p − c·t)
//   P' = p + (D.x·a·cos f,  a·sin f,  D.y·a·cos f)
export const G = 9.81;

export const WAVE_SETS = {
  // open sea, stylized: long swell + chop
  sea: [
    { dir: [1.0, 0.3], L: 64, s: 0.17 },
    { dir: [0.6, 1.0], L: 33, s: 0.15 },
    { dir: [-0.45, 1.0], L: 19, s: 0.13 },
    { dir: [1.0, -0.7], L: 10.5, s: 0.11 },
    { dir: [-1.0, -0.25], L: 6.2, s: 0.09 },
    { dir: [0.2, -1.0], L: 3.7, s: 0.07 },
  ],
  calm: [
    { dir: [1.0, 0.3], L: 48, s: 0.08 },
    { dir: [0.6, 1.0], L: 21, s: 0.07 },
    { dir: [-0.45, 1.0], L: 9, s: 0.06 },
    { dir: [1.0, -0.7], L: 4.5, s: 0.05 },
  ],
};

export function prepareWaves(set, { amplitude = 1, speed = 1 } = {}) {
  return set.map((w) => {
    const len = Math.hypot(w.dir[0], w.dir[1]);
    const k = (2 * Math.PI) / w.L;
    return { dx: w.dir[0] / len, dz: w.dir[1] / len, k, c: Math.sqrt(G / k) * speed, s: w.s * amplitude, a: (w.s * amplitude) / k };
  });
}

/** Displacement of the undisplaced grid point (px, pz) at time t. */
export function gerstner(waves, px, pz, t, out = { x: 0, y: 0, z: 0, nx: 0, ny: 1, nz: 0 }) {
  let x = 0, y = 0, z = 0;
  let tx = 1, ty = 0, tz = 0; // d/dx
  let bx = 0, by = 0, bz = 1; // d/dz
  for (const w of waves) {
    const f = w.k * (w.dx * px + w.dz * pz - w.c * t);
    const cf = Math.cos(f), sf = Math.sin(f);
    x += w.dx * w.a * cf; y += w.a * sf; z += w.dz * w.a * cf;
    tx -= w.dx * w.dx * w.s * sf; ty += w.dx * w.s * cf; tz -= w.dx * w.dz * w.s * sf;
    bx -= w.dx * w.dz * w.s * sf; by += w.dz * w.s * cf; bz -= w.dz * w.dz * w.s * sf;
  }
  // normal = normalize(cross(b, t))
  let nx = by * tz - bz * ty, ny = bz * tx - bx * tz, nz = bx * ty - by * tx;
  const nl = Math.hypot(nx, ny, nz) || 1;
  out.x = x; out.y = y; out.z = z; out.nx = nx / nl; out.ny = ny / nl; out.nz = nz / nl;
  return out;
}

/**
 * Surface height + normal at WORLD position (x, z): invert the horizontal Gerstner displacement
 * by fixed-point iteration (p = target − dispXZ(p)). 4 iterations → mm-level residual for s≤0.8.
 */
export function sampleOcean(waves, x, z, t, iterations = 4) {
  let px = x, pz = z;
  const d = { x: 0, y: 0, z: 0, nx: 0, ny: 1, nz: 0 };
  for (let i = 0; i < iterations; i++) {
    gerstner(waves, px, pz, t, d);
    px = x - d.x; pz = z - d.z;
  }
  gerstner(waves, px, pz, t, d);
  const residual = Math.hypot(px + d.x - x, pz + d.z - z);
  return { height: d.y, normal: [d.nx, d.ny, d.nz], residual };
}

/** GLSL for the same wave set (constants baked in → no uniform arrays, identical math). */
export function wavesGLSL(waves) {
  const f = (v) => (Number.isInteger(v) ? v.toFixed(1) : v.toPrecision(8));
  // Each wave fades out between 3L and 6L from the camera-centred grid origin (r): beyond that the
  // concentric grid (radial spacing ≈ 0.06·r) can't resolve it and per-vertex normals alias into facets.
  const body = waves.map((w) => {
    const L = (2 * Math.PI) / w.k;
    return `  att = 1.0 - smoothstep(${f(3 * L)}, ${f(6 * L)}, r);\n  gerstnerWave(vec2(${f(w.dx)}, ${f(w.dz)}), ${f(w.k)}, ${f(w.c)}, ${f(w.s)} * att, ${f(w.a)} * att, p, t, disp, tng, bin);`;
  }).join('\n');
  return /* glsl */ `
void gerstnerWave(vec2 D, float k, float c, float s, float a, vec2 p, float t,
                  inout vec3 disp, inout vec3 tng, inout vec3 bin) {
  float f = k * (dot(D, p) - c * t);
  float cf = cos(f), sf = sin(f);
  disp += vec3(D.x * a * cf, a * sf, D.y * a * cf);
  tng += vec3(-D.x * D.x * s * sf, D.x * s * cf, -D.x * D.y * s * sf);
  bin += vec3(-D.x * D.y * s * sf, D.y * s * cf, -D.y * D.y * s * sf);
}
vec3 gerstnerAll(vec2 p, float t, float r, out vec3 nrm) {
  vec3 disp = vec3(0.0), tng = vec3(1.0, 0.0, 0.0), bin = vec3(0.0, 0.0, 1.0);
  float att;
${body}
  nrm = normalize(cross(bin, tng));
  return disp;
}
float gerstnerMaxAmp() { return ${f(waves.reduce((s, w) => s + w.a, 0))}; }
`;
}
