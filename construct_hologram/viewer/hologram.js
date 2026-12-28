/* Construct viewer — a dependency-free WebGL2 renderer for compiled construct
 * geometry (format "construct-geometry" version 2).
 *
 * Everything is a pure function of the geometry, the seed and a time t, so any frame
 * can be reproduced exactly (?t=3.2) for review captures. The renderer only draws what
 * the compiler produced: it runs no scene-supplied code and fetches nothing.
 *
 * URL parameters: t (freeze time, seconds), view (hero|front|side|back|top|three-quarter|<scene view>),
 * motion (full|reduced), mode (light|provenance), ui (1|0), labels (1|0), caption (1|0),
 * rounds (1|0: show or never show the round timeline a `construct rounds` run recorded),
 * sheet (assembly|views|motion|life|provenance|all), fps (15|20|30|60|0), capture (1),
 * open (0..1: hold the articulations at this opening instead of playing them),
 * shift (x,y: move the framed object across the screen, in fractions of the half-viewport),
 * zoom (>1 pulls the camera back to leave room around the object).
 */
(function () {
  "use strict";

  // a world page carries its lines, fills and points packed (render.packed_page: little-endian Float32 in base64,
  // one chunk per placement run, in page order): turned back into the arrays before anything reads the geometry.
  // A world written as a folder (render.write_pieces) leaves out the chunks its placements own ([placement, null,
  // bytes]) and its solid view's bytes too ({bytes, inline}): they arrive in pieces (loadPieces), each put back
  // where the page holds it, so once all are in the arrays are the single page's, byte for byte
  (function unpack(g, sd) {
    if (!g || !g.packed) return;
    const W = g.pieces ? (window.HOLOGRAM_PIECES = { base: g.pieces.base, files: g.pieces.files, bytes: {}, runs: {},
                                                     done: false }) : null;
    const put = (u8, o, b64) => { const t = atob(b64); for (let i = 0; i < t.length; i++) u8[o + i] = t.charCodeAt(i); };
    const len = (b64) => (b64.length >> 2) * 3 - (b64.endsWith("==") ? 2 : b64.endsWith("=") ? 1 : 0);
    for (const [k, stride] of [["lines", 36], ["fills", 20], ["points", 28]]) {
      const chunks = g.packed[k] || [], u8 = new Uint8Array(chunks.reduce((n, c) => n + (c[1] === null ? c[2] : len(c[1])), 0));
      const runs = [];
      let o = 0;
      for (const c of chunks) {
        const n = c[1] === null ? c[2] : len(c[1]);
        if (c[1] !== null) put(u8, o, c[1]);
        runs.push([c[0] === null ? -1 : c[0], o / stride, n / stride]);
        o += n;
      }
      g[k] = new Float32Array(u8.buffer);
      if (W) { W.bytes[k] = u8; W.runs[k] = runs; }
    }
    delete g.packed;
    if (!W) return;
    W.loaded = new Uint8Array(((g.world || {}).placements || []).length).fill(1);
    for (const f of W.files) W.loaded[f.placement] = 0;
    if (sd && sd.pieces) for (const f of ["pos", "nrm", "sty", "pha", "idx"]) {
      const u8 = new Uint8Array(sd[f].bytes);
      for (const [o, b64] of sd[f].inline) put(u8, o, b64);
      sd[f] = W.bytes[f] = u8;
    }
  })(window.HOLOGRAM_GEOMETRY, window.HOLOGRAM_SOLID);
  const piecesPending = () => !!(window.HOLOGRAM_PIECES && !window.HOLOGRAM_PIECES.done);

  // ------------------------------------------------------------------------- palettes
  const hex = (h) => [parseInt(h.slice(1, 3), 16) / 255, parseInt(h.slice(3, 5), 16) / 255, parseInt(h.slice(5, 7), 16) / 255];
  // tones: accent, bright, hairline, structure, dust, identity(base), data, faint; then base and haze tints
  const PALETTES = {
    violet: { tones: ["#d16bd0", "#f6eaff", "#eadcf3", "#b7a4c8", "#9682d7", "#eadcf3", "#8fd3ff", "#6f6080"], base: "#070207", haze: "#d16bd0", haze2: "#9682d7" },
    cyan:   { tones: ["#44d6ff", "#e9fbff", "#d6f1f9", "#9dbcca", "#6c9cff", "#d6f1f9", "#9cffe0", "#4f6873"], base: "#01060a", haze: "#2fb6e0", haze2: "#6c7cff" },
    amber:  { tones: ["#ffb14a", "#fff4e0", "#f5e2c6", "#c8ae8d", "#ff8a5c", "#f5e2c6", "#ffd56b", "#6f5e49"], base: "#090502", haze: "#ff9a3a", haze2: "#ff6a4a" },
    green:  { tones: ["#57ff9a", "#ecfff4", "#d5f5e2", "#9cc4ad", "#62d4ff", "#d5f5e2", "#c6ff6b", "#4a6b58"], base: "#010804", haze: "#36d47e", haze2: "#3aa8d8" },
    ice:    { tones: ["#9fd8ff", "#f2faff", "#e0eef7", "#a9bfcf", "#b7a6ff", "#e0eef7", "#7ff0ff", "#56687a"], base: "#02050a", haze: "#7fb8e8", haze2: "#a090ff" },
    rose:   { tones: ["#ff6f9b", "#fff0f5", "#f6dce6", "#c9a6b6", "#ff9d6f", "#f6dce6", "#ffd1e3", "#735362"], base: "#0a0206", haze: "#ff4f86", haze2: "#ff8a5c" },
  };
  // identity light: a low-chroma tint over the structure tone (the place's own material)
  const IDENTITY = { "warm-wood": [0.88, 0.6, 0.34], stone: [0.8, 0.77, 0.7], steel: [0.62, 0.75, 0.88],
    brass: [0.96, 0.78, 0.4], bio: [0.45, 0.96, 0.72], ember: [1.0, 0.48, 0.26], ice: [0.7, 0.92, 1.0], paper: [0.96, 0.92, 0.82] };
  const CERT_CODE = { verified: 0, user_supplied: 1, inferred: 2, decorative: 3, traced: 4, size_verified: 5, shape_verified: 6,
    "inferred-1": 7, "inferred-2": 8, "inferred-3": 9, "inferred-4": 10, "traced-1": 11, "traced-2": 12,
    analogy: 13, "analogy-1": 14, "analogy-2": 15, "analogy-3": 16 };
  // the provenance view's colours, by CERT_CODE: verified stays white; a part verified on one axis only has its own colour
  const CERT_RGB = [[0.85, 0.97, 1.0], [0.45, 1.0, 0.62], [1.0, 0.72, 0.3], [0.95, 0.42, 0.95], [0.44, 0.62, 1.0],
    [0.25, 0.88, 1.0], [0.77, 0.55, 1.0],
    // shades: deeper the more firmly a guess is held to the real thing (geometry part.evidence)
    [0.42, 0.39, 0.34], [0.63, 0.53, 0.35], [0.89, 0.71, 0.42], [1.0, 0.52, 0.0], [0.62, 0.71, 1.0], [0.24, 0.42, 1.0],
    // by analogy (a lost column from a standing one): chartreuse, deeper the closer its comparable
    [0.74, 0.9, 0.36], [0.56, 0.62, 0.4], [0.68, 0.8, 0.38], [0.78, 0.98, 0.3]];
  const SHADES = { inferred: ["DESIGNED", "DESCRIBED", "SEEN", "SEEN AND CHECKED"], traced: ["NOT YET CHECKED", "CHECKED"] };
  const ANALOGY_SHADE = { type: 1, same_site: 2, same_building: 3 };
  // what the provenance view shows for a part: one word, or which axis (size, shape) is verified when they differ
  function provClass(p) {
    const a = p.certainty_axes;
    if (!a) return p.certainty;
    if (a.size === a.shape) return a.size;
    return a.size === "verified" ? "size_verified" : a.shape === "verified" ? "shape_verified" : p.certainty;
  }
  // the colour code: the class, shaded by its evidence where it has one
  function provCode(p) {
    const k = provClass(p);
    if (k === "analogy" && p.analogy) return CERT_CODE["analogy-" + ANALOGY_SHADE[p.analogy.strength]] || CERT_CODE.analogy;
    const c = p.evidence && SHADES[k] ? CERT_CODE[k + "-" + p.evidence] : CERT_CODE[k];
    return c === undefined ? CERT_CODE.inferred : c;
  }
  const rgbCss = (c) => "rgb(" + c.map((x) => Math.round(x * 255)).join(",") + ")";
  const ROLE_CODE = { mass: 0, structure: 1, detail: 2, identity: 3, data: 4, ornament: 5, ground: 6, artwork: 7 };
  // the solid view's order where surfaces meet in one plane (a building's floor flush with the ground, a deck over a
  // floor, a moulding on its gable): each part sits a few steps of the 24-bit depth buffer toward the eye, by what it
  // is (measured terrain, then the ground laid on it, then the rest, then a detail laid on any of them) and, among
  // parts of one kind, by its place in the list, so two flush faces always resolve the same way instead of fighting
  // in stripes as the view moves (owner, 22 Dec: Sedlec, Golden Lane, the Pagoda). Under a pixel at the distance
  // looked at (29 steps: about 2 cm across a world's whole view, 137 m away); the hologram's lines and fills stay.
  const DEPTH_STEPS = { terrain: 0, ground: 3, part: 6, detail: 20 }, DEPTH_TIE = 4, DEPTH_TIE_STEP = 3;
  function depthSteps(part, index) {   // a part's steps toward the eye in the solid view (whole, at most 29: under 32)
    if (!part) return 0;
    if (part.shape === "terrain") return DEPTH_STEPS.terrain;
    if (part.role === "ground") return DEPTH_STEPS.ground;
    return (part.role === "detail" ? DEPTH_STEPS.detail : DEPTH_STEPS.part) + DEPTH_TIE_STEP * (index % DEPTH_TIE);
  }
  const SOLID_SAMPLES = 4;  // the solid view's multisampling (where the browser allows it)
  const EVENT_CODE = { scan: 1, sweep: 2, wave: 3, shimmer: 4, glitch: 5, brownout: 6, propagate: 7, tear: 8, burst: 9 };
  const EVENT_SECONDS = { scan: 2.6, sweep: 2.2, wave: 3.2, shimmer: 2.4, glitch: 0.7, brownout: 1.1, propagate: 2.4, tear: 0.9, burst: 2.0 };

  // ------------------------------------------------------------------------- shaders
  const COMMON = `#version 300 es
precision highp float;
precision highp int;
uniform mat4 uVP;
uniform vec3 uEye;
uniform vec2 uViewport;      // device pixels of this viewport
uniform float uDpr;
uniform highp sampler2D uStyles;
uniform vec3 uPalette[8];
uniform vec3 uCertColor[17];
uniform float uMode;         // 0 light, 1 provenance
uniform float uBuild;        // build progress 0..1 (beyond 1: complete)
uniform float uTime;
uniform vec4 uEvent;         // kind, progress 0..1, strength, seed
uniform vec4 uEventP;        // kind-specific: origin/axis data
uniform vec4 uBounds;        // centre xyz, radius
// the constructs a world places many times, every copy of every one in one draw (instancing): their own lines,
// fills, points or surfaces in uInstData, and a table of copies (9 texels each: three rows of rotation times scale
// and offset; first style, assembly start and span; then per kind where its data starts, how much, where its draw
// starts and where its first line was). A vertex finds its copy by the draw's own count.
uniform float uInstOn;       // 1 while the copies are drawn
uniform int uCopyN;          // copies in the table
uniform highp sampler2D uInstData;
uniform highp sampler2D uInstCopies;
uniform highp sampler2D uInstIdx;   // the surfaces' indices, four a texel
vec4 cR0, cR1, cR2, cX;
vec4 texAt(highp sampler2D t, int i) { return texelFetch(t, ivec2(i % 1280, i / 1280), 0); }
int copyOf(int i, int col) {   // the last copy whose draw starts at or before i
  int lo = 0, hi = uCopyN - 1;
  while (lo < hi) { int mid = (lo + hi + 1) / 2; if (int(texAt(uInstCopies, mid * 9 + col).z + 0.5) <= i) lo = mid; else hi = mid - 1; }
  cR0 = texAt(uInstCopies, lo * 9); cR1 = texAt(uInstCopies, lo * 9 + 1); cR2 = texAt(uInstCopies, lo * 9 + 2); cX = texAt(uInstCopies, lo * 9 + 3);
  return lo;
}
vec3 instAt(vec3 p) { return vec3(dot(cR0.xyz, p) + cR0.w, dot(cR1.xyz, p) + cR1.w, dot(cR2.xyz, p) + cR2.w); }
vec3 instTurn(vec3 n) { return normalize(vec3(dot(cR0.xyz, n), dot(cR1.xyz, n), dot(cR2.xyz, n))); }
float instPhase(float v) { return cX.y + cX.z * clamp(v, 0.0, 1.0); }
uniform vec2 uYRange;        // ground y, top y
uniform highp sampler2D uPose; // a record per motion slot, then per articulation chain (rec()): 4 texels of matrix, 1 of gain
uniform float uJointBase;    // the first chain's row (rows before it are the motion slots)
uniform float uPlaceBase;    // a world being arranged: the first placement's row (after the chains), else -1
uniform float uGhost;        // pre-build ghost image 0..1
uniform float uStabilise;    // glow surplus after the build
uniform float uGlobalAlpha;
uniform float uFogDensity;
uniform float uLife;         // ambient life 0..1
uniform highp sampler2D uHist; // a historical construct or world (history.js): two texels per part
uniform float uHistOn;       // 1: parts stand in periods
uniform float uHistT;        // a change of period: 0 the period left .. 1 the period shown
uniform float uEpi;          // 1: assemble in the epistemic order (each part's rank, 1..7)
uniform float uLens;         // 1: the source lens is on (lit parts rest on the source under the pointer)

float h1(float n) { return fract(sin(n * 12.9898 + uEvent.w * 78.233) * 43758.5453); }
float band(float x, float front, float w) { float d = (x - front) / w; return exp(-d * d); }
float strike(float t) { return smoothstep(0.0, 0.08, t) * (1.0 - smoothstep(0.7, 1.0, t)) * (0.75 + 0.25 * step(0.5, fract(t * 5.0))); }

// style and pose records sit 256 to a row, 5 texels each: a world with thousands of them stays inside the
// texture size every GPU (and software WebGL, 8192) allows
ivec2 rec(int i, int k) { return ivec2((i % 256) * 5 + k, i / 256); }
vec4 styleA(float s) { return texelFetch(uStyles, rec(int(s + 0.5), 0), 0); }  // tone, alpha, width, glow
vec4 styleB(float s) { return texelFetch(uStyles, rec(int(s + 0.5), 1), 0); }  // dash, fade, part, slot
vec4 styleC(float s) { return texelFetch(uStyles, rec(int(s + 0.5), 2), 0); }  // occluder, certainty, role, drift
vec4 styleD(float s) { return texelFetch(uStyles, rec(int(s + 0.5), 3), 0); }  // joint, colour (r, g, b or -1)
vec4 styleE(float s) { return texelFetch(uStyles, rec(int(s + 0.5), 4), 0); }  // a world's placement (or -1); the solid view's own colour

mat4 poseAt(int r) {
  return mat4(texelFetch(uPose, rec(r, 0), 0), texelFetch(uPose, rec(r, 1), 0),
              texelFetch(uPose, rec(r, 2), 0), texelFetch(uPose, rec(r, 3), 0));
}
// periodic motion about the rest pose, then the articulation chain carries it
vec3 moved(vec3 p, float slot, float joint, inout float gain) {
  if (slot >= -0.5) { int i = int(slot + 0.5); p = (poseAt(i) * vec4(p, 1.0)).xyz; gain *= texelFetch(uPose, rec(i, 4), 0).x; }
  if (joint >= -0.5) p = (poseAt(int(uJointBase + 0.5) + int(joint + 0.5)) * vec4(p, 1.0)).xyz;
  return p;
}
// a world being arranged by hand: each placement's row holds where it has been moved to and how bright it is drawn
float placeRow(float k) { return (uPlaceBase < -0.5 || k < -0.5) ? -1.0 : uPlaceBase + k; }
// a world's page draws what the camera needs: a part whose largest copy, seen from the nearest any of it can be,
// would come to less than uLod.y device pixels is not drawn (uLod.x: device pixels a metre makes at depth 1; off at 0)
uniform vec2 uLod;
uniform highp sampler2D uPartBox;   // per part: the centre and half-diagonal of all its copies; its largest copy's size
bool unseen(float part) {
  if (uLod.y <= 0.0 || part < -0.5) return false;
  int i = int(part + 0.5);
  vec4 a = texAt(uPartBox, i * 2), b = texAt(uPartBox, i * 2 + 1);
  float w = (uVP * vec4(a.xyz, 1.0)).w - a.w;
  return w > 0.0 && b.x * uLod.x < uLod.y * w;
}
vec3 placed(vec3 p, float row) { return row < -0.5 ? p : (poseAt(int(row + 0.5)) * vec4(p, 1.0)).xyz; }
float placeGain(float row) { return row < -0.5 ? 1.0 : texelFetch(uPose, rec(int(row + 0.5), 4), 0).x; }
// a part in time. A: x present in the period left, y in the period shown, z state (0 surviving, 1 lost,
// 2 restored, 3 later), w rank. B: x lit by the source lens, y the part's lowest point, z a ghost of what is lost
vec4 histA(float part) { int i = int(part + 0.5); return texelFetch(uHist, ivec2((i % 640) * 2, i / 640), 0); }
vec4 histB(float part) { int i = int(part + 0.5); return texelFetch(uHist, ivec2((i % 640) * 2 + 1, i / 640), 0); }
float histE() { return smoothstep(0.0, 1.0, clamp(uHistT, 0.0, 1.0)); }
float histK(vec4 h) { return h.x == h.y ? h.y : (h.y > h.x ? histE() : 1.0 - histE()); }
// NOW: lost parts drift down to their footprints and dissolve; THEN: their footprints trace in light, then they rise
// and lock into place, glitching as they come and go
vec3 histMove(vec3 p, vec4 h, vec4 hb, float id) {
  if (uHistOn < 0.5 || h.x == h.y) return p;
  float e = histE(), R = uBounds.w;
  if (h.y > h.x) p.y = hb.y + (p.y - hb.y) * max(smoothstep(0.35, 1.0, e), 0.003);
  else p.y = hb.y + (p.y - hb.y) * (1.0 - 0.55 * e) - 0.06 * R * e;
  float g = sin(3.14159 * e);
  p.x += (h1(floor(uTime * 12.0) + id * 0.37) - 0.5) * 0.03 * R * g * step(0.72, h1(floor(p.y * 9.0 / R) + floor(uTime * 10.0)));
  return p;
}
float histVis(vec4 h, vec4 hb) {
  if (uHistOn < 0.5) return 1.0;
  float e = histE(), v = h.x == h.y ? h.y : (h.y > h.x ? smoothstep(0.0, 0.12, e) : 1.0 - smoothstep(0.25, 1.0, e));
  if (hb.z > 0.5) v = max(v, 0.2);
  if (uLens > 0.5) v *= hb.x > 0.5 ? 1.25 : 0.1;
  return v * (h.z > 2.5 && uMode > 0.5 ? 0.6 : 1.0);   // later additions fade (in the provenance view)
}
float histTrace(vec4 h) { return (uHistOn < 0.5 || h.y <= h.x) ? 0.0 : smoothstep(0.0, 0.08, histE()) * (1.0 - smoothstep(0.3, 0.55, histE())); }
float histPhase(float ph, vec4 h, float part) { return (uHistOn > 0.5 && uEpi > 0.5 && part > -0.5) ? (max(h.w, 1.0) - 1.0 + ph) / 7.0 : ph; }
// the light view draws every part in the standard Measured Light look, whatever its period or grade; the
// provenance view (P) draws archaeology's convention: solid standing, dashed lost or restored, dotted conjectural
// (ranks 6 and 7), and the ghosts of what is lost dotted
float histDash(vec4 h, vec4 hb, float d) {
  if (uHistOn < 0.5 || uMode < 0.5) return d;
  if (hb.z > 0.5 && histK(h) < 0.5) return 2.0;
  bool lost = h.z > 0.5 && h.z < 1.5, restored = h.z > 1.5 && h.z < 2.5;
  if (lost) return max(d, h.w >= 6.0 ? 2.0 : 1.0);
  if (restored) return max(d, 1.0);
  return d;
}
// what is lost is drawn in a cooler ghost light over its provenance colour (the provenance view only)
vec3 histTint(vec3 c, vec4 h, vec4 hb) {
  if (uHistOn < 0.5 || uMode < 0.5 || !((h.z > 0.5 && h.z < 1.5) || (hb.z > 0.5 && histK(h) < 0.5))) return c;
  return mix(c, vec3(0.62, 0.86, 1.0) * max(max(c.r, c.g), c.b), 0.38);
}
// what an event does to where a point is drawn
vec3 displaced(vec3 p, float id) {
  int k = int(uEvent.x + 0.5);
  float t = uEvent.y, s = uEvent.z, R = uBounds.w;
  float hy = (p.y - uYRange.x) / max(uYRange.y - uYRange.x, 1e-4);
  if (k == 3) { // wave: a breath rises through it, pushing outward a little
    vec2 d = p.xz - uBounds.xz; float l = length(d);
    p.xz += (l > 1e-4 ? d / l : vec2(0.0)) * 0.025 * R * s * band(hy, t * 1.3 - 0.15, 0.12);
  } else if (k == 5) { // glitch: a slice loses registration, stepped
    float lo = uEventP.x, hi = uEventP.y;
    if (hy > lo && hy < hi) p.x += (h1(floor(t * 9.0)) - 0.5) * 0.09 * R * s * strike(t);
  } else if (k == 8) { // tear: a height band jitters along x
    if (hy > uEventP.x && hy < uEventP.y) p.x += sin(p.y * 40.0 + t * 60.0) * 0.012 * R * s * strike(t);
  } else if (k == 9) { // burst: thrown outward, then gathered back
    vec3 d = p - uBounds.xyz; p += d * 0.12 * s * sin(3.14159 * t) * (0.5 + h1(id));
  }
  if (uGhost > 0.0) p.x += (h1(floor(uTime * 14.0) + p.y * 3.0) - 0.5) * 0.03 * R * uGhost * step(0.6, h1(floor(p.y * 6.0 / R) + floor(uTime * 8.0)));
  return p;
}
// how bright an event makes a point (1 = unchanged)
float eventGain(vec3 p, float id) {
  int k = int(uEvent.x + 0.5);
  if (k == 0) return 1.0;
  float t = uEvent.y, s = uEvent.z;
  float hy = (p.y - uYRange.x) / max(uYRange.y - uYRange.x, 1e-4);
  if (k == 1) return 1.0 + 1.8 * s * band(hy, t * 1.25 - 0.12, 0.05);                     // scan
  if (k == 2) { float a = dot(p - uBounds.xyz, uEventP.xyz) / uBounds.w;                  // sweep
                return 1.0 + 1.4 * s * band(a, mix(-1.2, 1.2, t), 0.22); }
  if (k == 3) return 1.0 + 0.9 * s * band(hy, t * 1.3 - 0.15, 0.12);                      // wave
  if (k == 4) return 1.0 + 1.6 * s * step(0.86, h1(id + floor(uTime * 10.0))) * sin(3.14159 * t); // shimmer
  if (k == 5) return (hy > uEventP.x && hy < uEventP.y) ? 1.0 + 1.3 * s * strike(t) : 1.0;  // glitch
  if (k == 6) return (dot(p - uBounds.xyz, uEventP.xyz) > 0.0) ? 1.0 - 0.85 * min(s, 1.0) * strike(t) : 1.0; // brownout
  if (k == 7) { float d = length(p - uEventP.xyz) / uBounds.w;                             // propagate
                return 1.0 + 1.7 * s * band(d, t * 2.2, 0.16); }
  if (k == 8) return (hy > uEventP.x && hy < uEventP.y) ? 1.0 + 1.1 * s * strike(t) : 1.0;  // tear
  if (k == 9) return 1.0 + 1.2 * s * sin(3.14159 * t);                                      // burst
  return 1.0;
}
vec3 toneColor(float tone, float cert, vec4 d) {
  if (uMode > 0.5) return uCertColor[int(cert + 0.5)];
  if (d.y >= 0.0) return d.yzw;   // the part's own colour (look.color)
  return uPalette[int(tone + 0.5)];
}
float fogOf(vec3 p, float fade) {
  if (fade < -0.5) return 1.0;   // a world's sky: far by design, at its real angular size, never hazed away
  float beyond = max(distance(p, uEye) - (distance(uBounds.xyz, uEye) - 0.3 * uBounds.w), 0.0) / uBounds.w;
  return exp(-uFogDensity * beyond * (1.0 + 0.7 * fade));
}
`;

  const LINE_VS = COMMON + `
layout(location=0) in vec2 corner;
layout(location=1) in vec3 iA;
layout(location=2) in vec3 iB;
layout(location=3) in float iStyle;
layout(location=4) in vec2 iPhase;
uniform float uInk;     // under-stroke pass
uniform float uHidden;  // 1 front, <1 behind glass
out vec4 vColor; out float vAcross; out float vHalf; out float vGlow; out float vDash; out float vPhase; out float vDashKind; out float vTip; out float vHist;
void main() {
  vec3 aA = iA, aB = iB; float aStyle = iStyle; vec2 aPhase = iPhase; float idv = float(gl_InstanceID);
  if (uInstOn > 0.5) {
    int k = copyOf(gl_InstanceID, 4);
    vec4 e = texAt(uInstCopies, k * 9 + 4);
    int local = gl_InstanceID - int(e.z + 0.5), seg = int(e.x + 0.5) + local;
    vec4 t0 = texAt(uInstData, seg * 3), t1 = texAt(uInstData, seg * 3 + 1), t2 = texAt(uInstData, seg * 3 + 2);
    aA = instAt(t0.xyz); aB = instAt(vec3(t0.w, t1.xy)); aStyle = t1.z + cX.x;
    aPhase = vec2(instPhase(t1.w), instPhase(t2.x)); idv = float(local) + e.w;
  }
  vec4 sa = styleA(aStyle), sb = styleB(aStyle), sc = styleC(aStyle), sd = styleD(aStyle);
  if (unseen(sb.z)) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); vColor = vec4(0.0); return; }
  float gain = 1.0;
  float id = idv;
  float pr = placeRow(styleE(aStyle).x);
  vec4 hA = vec4(1.0, 1.0, 0.0, 1.0), hB = vec4(0.0);
  if (uHistOn > 0.5 && sb.z > -0.5) { hA = histA(sb.z); hB = histB(sb.z); }
  vHist = histVis(hA, hB);
  vec3 a = displaced(histMove(placed(moved(aA, sb.w, sd.x, gain), pr), hA, hB, sb.z), id),
       b = displaced(histMove(placed(moved(aB, sb.w, sd.x, gain), pr), hA, hB, sb.z), id + 0.5);
  gain *= placeGain(pr);
  vec4 ca = uVP * vec4(a, 1.0), cb = uVP * vec4(b, 1.0);
  float near = 0.02;
  if (ca.w < near && cb.w < near) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); vColor = vec4(0.0); return; }
  if (ca.w < near) ca = mix(ca, cb, (near - ca.w) / (cb.w - ca.w));
  if (cb.w < near) cb = mix(cb, ca, (near - cb.w) / (ca.w - cb.w));
  vec2 hv = 0.5 * uViewport;
  vec2 pa = ca.xy / ca.w * hv, pb = cb.xy / cb.w * hv, d = pb - pa;
  float len = length(d);
  vec2 dir = len > 1e-4 ? d / len : vec2(1.0, 0.0), nrm = vec2(-dir.y, dir.x);
  vec3 mid = mix(a, b, corner.x);
  float ev = eventGain(mid, id);
  float half_ = 0.5 * sa.z * uDpr * (hA.z > 2.5 && uMode > 0.5 ? 0.6 : 1.0);   // later additions: thin (provenance view)
  float glow = sa.w * uDpr * (1.0 + 0.6 * uStabilise) + (ev > 1.05 ? 2.5 * uDpr * min(ev - 1.0, 1.5) : 0.0);
  if (uInk > 0.5) { half_ += 1.4 * uDpr; glow = 0.0; }
  float ext = half_ + glow + 1.0;
  vec4 c = corner.x < 0.5 ? ca : cb;
  // across: the full width with its glow; along: only the anti-aliased edge, so joints do not bead
  float along = min(half_ + 1.0, 1.0);
  vec2 off = nrm * corner.y * ext + dir * (corner.x < 0.5 ? -along : along);
  c.xy += off / hv * c.w;
  gl_Position = c;
  vAcross = corner.y * ext; vHalf = half_; vGlow = glow;
  vDash = corner.x * distance(aA, aB) / max(uBounds.w, 1e-4);
  vDashKind = histDash(hA, hB, sb.x);
  vPhase = histPhase(mix(aPhase.x, aPhase.y, corner.x), hA, sb.z);
  float fog = fogOf(mid, sb.y);
  float alpha = sa.y * fog * gain * uGlobalAlpha * uHidden * histVis(hA, hB);
  vTip = 0.0;
  if (uInk > 0.5) { vColor = vec4(0.0, 0.0, 0.0, min(0.62, alpha * 0.8)); return; }
  float tr = histTrace(hA);
  vec3 col = histTint(toneColor(sa.x, sc.y, sd), hA, hB) * ev * (1.0 + 0.35 * uStabilise + 1.8 * tr);
  float a2 = clamp(alpha * min(ev, 1.6) * (1.0 + tr), 0.0, 1.0);
  vColor = vec4(col * a2, a2);
}`;

  const LINE_FS = `#version 300 es
precision highp float;
in vec4 vColor; in float vAcross; in float vHalf; in float vGlow; in float vDash; in float vPhase; in float vDashKind; in float vTip; in float vHist;
uniform float uBuild; uniform float uDashScale;
out vec4 o;
void main() {
  if (vHist <= 0.0 || vPhase > uBuild + 0.0005) discard;
  float reveal = smoothstep(vPhase - 0.0005, vPhase + 0.035, uBuild);
  float tip = uBuild < 1.0 ? exp(-pow((uBuild - vPhase) / 0.02, 2.0)) : 0.0;
  if (vDashKind > 0.5) {
    float u = fract(vDash * uDashScale);
    if (vDashKind < 1.5 ? u > 0.56 : (u > 0.22)) discard;
  }
  float d = abs(vAcross);
  float w = max(vHalf, 0.5);
  float core = (1.0 - smoothstep(w - 0.5, w + 0.5, d)) * min(1.0, vHalf * 2.0);
  float halo = 0.0;
  if (vGlow > 0.0) { float t = max(d - vHalf, 0.0) / vGlow; halo = 0.42 * exp(-4.0 * t * t); }
  float cov = clamp(core + halo * (1.0 - core), 0.0, 1.0) * reveal;
  if (cov < 0.004) discard;
  vec4 c = vColor * (1.0 + 2.2 * tip);
  o = vec4(c.rgb * cov, min(1.0, c.a) * mix(cov, cov * 0.7, 1.0 - core));
}`;

  const FILL_VS = COMMON + `
layout(location=0) in vec3 iPos;
layout(location=1) in float iStyle;
layout(location=2) in float iPhase;
out vec3 vWorld; out vec4 vTint; out float vPhase; out float vOcc; out float vHist;
void main() {
  vec3 aPos = iPos; float aStyle = iStyle, aPhase = iPhase, tri = float(gl_VertexID / 3);
  if (uInstOn > 0.5) {
    int k = copyOf(gl_VertexID, 5);
    vec4 e = texAt(uInstCopies, k * 9 + 5);
    int local = gl_VertexID - int(e.z + 0.5), v = int(e.x + 0.5) + local;
    vec4 a = texAt(uInstData, v * 2), b = texAt(uInstData, v * 2 + 1);
    aPos = instAt(a.xyz); aStyle = a.w + cX.x; aPhase = instPhase(b.x); tri = float(local / 3) + e.w;
  }
  vec4 sa = styleA(aStyle), sb = styleB(aStyle), sc = styleC(aStyle), sd = styleD(aStyle);
  if (unseen(sb.z)) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); vTint = vec4(0.0); return; }
  float gain = 1.0;
  float pr = placeRow(styleE(aStyle).x);
  vec4 hA = vec4(1.0, 1.0, 0.0, 1.0), hB = vec4(0.0);
  if (uHistOn > 0.5 && sb.z > -0.5) { hA = histA(sb.z); hB = histB(sb.z); }
  vec3 p = displaced(histMove(placed(moved(aPos, sb.w, sd.x, gain), pr), hA, hB, sb.z), tri);
  vHist = histVis(hA, hB);
  gain *= placeGain(pr);
  vWorld = p; vPhase = histPhase(aPhase, hA, sb.z); vOcc = sc.x;
  float ev = eventGain(p, tri);
  vTint = vec4(histTint(toneColor(sa.x, sc.y, sd), hA, hB) * ev, sa.y * gain * fogOf(p, sb.y) * uGlobalAlpha * histVis(hA, hB) * (1.0 - 0.6 * histTrace(hA)));
  gl_Position = uVP * vec4(p, 1.0);
}`;
  const FILL_FS = `#version 300 es
precision highp float;
in vec3 vWorld; in vec4 vTint; in float vPhase; in float vOcc; in float vHist;
uniform vec3 uEye; uniform float uBuild; uniform vec3 uBase;
out vec4 o;
void main() {
  // Zero alpha is not enough: even an invisible fill would still write depth.
  if (vHist <= 0.0 || vPhase > uBuild + 0.0005) discard;
  float reveal = smoothstep(vPhase, vPhase + 0.06, uBuild);
  vec3 n = normalize(cross(dFdx(vWorld), dFdy(vWorld)));
  float facing = abs(dot(n, normalize(uEye - vWorld)));
  float fres = pow(1.0 - facing, 2.0);
  if (vOcc > 0.5) { float a = 0.55 * reveal * vTint.a / max(vTint.a, 1e-4) * 0.9; o = vec4(uBase * a, a); return; }
  float a = vTint.a * (0.35 + 1.6 * fres) * reveal;
  o = vec4(mix(uBase, vTint.rgb, 0.55) * a, a);
}`;

  // the solid view (S): the construct's surfaces as a modelling program shows them, lit by a studio light that
  // moves with the eye; colour: the part's own (look.color), its provenance (P) or clay
  const SOLID_VS = COMMON + `
layout(location=0) in vec3 iPosN;
layout(location=1) in vec3 iNrm;
layout(location=2) in float iStyle;
layout(location=3) in float iPhase;
uniform vec3 uLo; uniform vec3 uSpan; uniform float uFly; uniform float uReveal;
uniform float uDepthUnit;           // one step of the depth buffer toward the eye (clip z per w)
uniform int uDrawOff, uDrawId;      // the copies' surfaces: this draw's place in the list of draws
uniform highp sampler2D uInstBases; // each draw's first copy in the table
out vec3 vWorld; out vec3 vNrm; out vec3 vBase; out float vPhase; out float vHist;
void main() {
  vec3 p0 = uLo + iPosN * uSpan, aNrm = iNrm; float aStyle = iStyle, aPhase = iPhase;
  if (uInstOn > 0.5) {   // a copy of a construct placed many times: its surfaces in its own frame, placed
#ifdef MULTI
    int draw = gl_DrawID + uDrawOff;
#else
    int draw = uDrawId;
#endif
    int k = int(texAt(uInstBases, draw).x + 0.5) + gl_InstanceID;
    cR0 = texAt(uInstCopies, k * 4); cR1 = texAt(uInstCopies, k * 4 + 1); cR2 = texAt(uInstCopies, k * 4 + 2); cX = texAt(uInstCopies, k * 4 + 3);
    p0 = instAt(iPosN); aNrm = instTurn(iNrm); aStyle = iStyle + cX.x; aPhase = instPhase(iPhase);
  }
  vec4 sb = styleB(aStyle), sc = styleC(aStyle), sd = styleD(aStyle);
  if (unseen(sb.z)) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); vHist = 0.0; return; }
  float gain = 1.0, g2 = 1.0;
  float pr = placeRow(styleE(aStyle).x);
  vec4 hA = vec4(1.0, 1.0, 0.0, 1.0), hB = vec4(0.0);
  if (uHistOn > 0.5 && sb.z > -0.5) { hA = histA(sb.z); hB = histB(sb.z); }
  vec3 p = histMove(placed(moved(p0, sb.w, sd.x, gain), pr), hA, hB, sb.z);
  float ph = histPhase(aPhase, hA, sb.z);
  vHist = histVis(hA, hB);   // absence is independent of build progress, including buildTo overrides
  p.y += (1.0 - smoothstep(ph, ph + uReveal * 1.25, uBuild)) * uFly * uBounds.w;   // a piece drops into place
  vec3 q = placed(moved(p0 + aNrm * 0.01 * uBounds.w, sb.w, sd.x, g2), pr);   // the normal turns with its part
  vWorld = p; vNrm = q - p; vPhase = ph;
  vec4 se = styleE(aStyle);   // .yzw: the part's own colour for the solid view (or -1)
  vBase = uMode > 0.5 ? uCertColor[int(sc.y + 0.5)] : (se.y >= 0.0 ? se.yzw : vec3(0.72, 0.71, 0.73));
  gl_Position = uVP * vec4(p, 1.0);
  // each part a few depth steps toward the eye by what it is (depthSteps: terrain, ground, the rest, a detail laid
  // on them), as a polygon offset would, so faces two parts share resolve the same way every frame instead of
  // fighting in stripes as the view moves; where it lands on the screen is unchanged
  gl_Position.z -= fract(sc.z) * 64.0 * uDepthUnit * gl_Position.w;
}`;
  const SOLID_FS = `#version 300 es
precision highp float;
in vec3 vWorld; in vec3 vNrm; in vec3 vBase; in float vPhase; in float vHist;
uniform vec3 uEye; uniform float uBuild; uniform float uClear; uniform vec2 uHi; uniform float uReveal; uniform float uFrom;
uniform float uCut;   // a cutaway: surfaces nearer the eye than this are not drawn (a wall between you and the room)
out vec4 o;
void main() {
  if (vHist < 0.5) discard;   // no surface or depth for an absent part (or one dimmed by the lens)
  // a cutaway takes away walls and what stands between the eye and its subject, never the floor, road or ground
  // below the eye (a camera at street level would otherwise look down into a hole)
  if (uCut > 0.0 && distance(vWorld, uEye) < uCut && !(abs(normalize(vNrm).y) > 0.7 && vWorld.y < uEye.y - 0.05)) discard;
  bool ghost = uClear > 1.5;   // what was built before a sub-assembly at the bench (uFrom): a faint ghost around it
  if (vPhase > uBuild + 0.0005 || (ghost ? vPhase >= uFrom - 1e-4 : vPhase < uFrom - 1e-4)) discard;
  float hi = (vPhase >= uHi.x && vPhase < uHi.y) ? 1.0 : 0.0;   // the pieces of the step being shown
  float reveal = smoothstep(vPhase, vPhase + uReveal, uBuild);
  vec3 v = normalize(uEye - vWorld);
  vec3 n = normalize(vNrm);
  if (dot(n, v) < 0.0) n = -n;                      // open surfaces are seen from both sides
  vec3 up = vec3(0.0, 1.0, 0.0);
  vec3 side = normalize(cross(up, v) + vec3(1e-4, 0.0, 0.0));
  vec3 key = normalize(v * 0.55 + up * 0.75 - side * 0.45), fill = normalize(v * 0.6 - up * 0.1 + side * 0.8);
  float d = 0.62 * max(dot(n, key), 0.0) + 0.22 * max(dot(n, fill), 0.0);
  float sky = 0.5 + 0.5 * n.y;                      // a soft sky above, a darker floor below
  vec3 amb = mix(vec3(0.16, 0.15, 0.17), vec3(0.34, 0.34, 0.37), sky);
  float spec = pow(max(dot(n, normalize(key + v)), 0.0), 48.0) * 0.28;
  float rim = pow(1.0 - max(dot(n, v), 0.0), 3.0) * 0.18;
  vec3 c = vBase * (amb + d) + vec3(spec + rim);
  if (ghost) { float a = 0.05 + 0.2 * pow(1.0 - max(dot(n, v), 0.0), 2.0); o = vec4(mix(c, vec3(0.6), 0.5) * a, a); return; }
  c = mix(c, c * 0.85, step(uHi.x, uHi.y - 1e-6) * (1.0 - hi))   // the rest steps back, a little;
      + hi * pow(1.0 - max(dot(n, v), 0.0), 4.0) * vec3(0.6, 0.4, 0.1);   // the new pieces' outlines glow warm, their paint unchanged
  if (uClear > 0.5) { float a = (0.22 + 0.5 * pow(1.0 - max(dot(n, v), 0.0), 2.0)) * reveal; o = vec4(mix(c, vec3(0.75, 0.85, 0.9), 0.5) * a, a); return; }
  o = vec4(c * reveal, reveal);
}`;

  const POINT_VS = COMMON + `
layout(location=0) in vec2 corner;
layout(location=1) in vec3 iPos;
layout(location=2) in float iSize;
layout(location=3) in float iStyle;
layout(location=4) in float iShape;
layout(location=5) in float iPhase;
out vec4 vColor; out vec2 vUv; out float vShape; out float vPhase; out float vHist;
void main() {
  vec3 aPos = iPos; float aStyle = iStyle, aPhase = iPhase, aSize = iSize, aShape = iShape, idv = float(gl_InstanceID);
  if (uInstOn > 0.5) {
    int k = copyOf(gl_InstanceID, 6);
    vec4 e = texAt(uInstCopies, k * 9 + 6);
    int local = gl_InstanceID - int(e.z + 0.5), q = int(e.x + 0.5) + local;
    vec4 t0 = texAt(uInstData, q * 2), t1 = texAt(uInstData, q * 2 + 1);
    aPos = instAt(t0.xyz); aSize = t0.w; aStyle = t1.x + cX.x; aShape = t1.y; aPhase = instPhase(t1.z); idv = float(local) + e.w;
  }
  vec4 sa = styleA(aStyle), sb = styleB(aStyle), sc = styleC(aStyle), sd = styleD(aStyle);
  if (unseen(sb.z)) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); vColor = vec4(0.0); return; }
  float gain = 1.0; float id = idv;
  float pr = placeRow(styleE(aStyle).x);
  vec4 hA = vec4(1.0, 1.0, 0.0, 1.0), hB = vec4(0.0);
  if (uHistOn > 0.5 && sb.z > -0.5) { hA = histA(sb.z); hB = histB(sb.z); }
  vec3 p = histMove(placed(moved(aPos, sb.w, sd.x, gain), pr), hA, hB, sb.z);
  vHist = histVis(hA, hB);
  gain *= placeGain(pr) * histVis(hA, hB);
  float drift = sc.w;
  float life = 1.0;
  if (drift > 0.5) { // rising motes (the projector's): wrap within a column, fade at both ends
    float hgt = uBounds.w * 1.6;
    float k = fract(h1(id * 3.1) + uTime * (0.03 + 0.03 * h1(id)));
    p.y += k * hgt; life = sin(3.14159 * k);
  } else if (uLife > 0.0 && int(sc.z + 0.5) == 5) { // decorative dust breathes
    p += vec3(sin(uTime * 0.5 + id), sin(uTime * 0.37 + id * 1.7), cos(uTime * 0.43 + id)) * 0.012 * uBounds.w * uLife;
  }
  p = displaced(p, id);
  float ev = eventGain(p, id);
  vec4 c = uVP * vec4(p, 1.0);
  float size = aSize * uDpr * (1.0 + 0.4 * (ev - 1.0));
  c.xy += corner * size / uViewport * c.w;
  gl_Position = c;
  vUv = corner; vShape = aShape; vPhase = histPhase(aPhase, hA, sb.z);
  float a = sa.y * gain * life * fogOf(p, sb.y) * uGlobalAlpha * min(ev, 1.8);
  vColor = vec4(toneColor(sa.x, sc.y, sd) * min(ev, 2.0) * a, a);
}`;
  const POINT_FS = `#version 300 es
precision highp float;
in vec4 vColor; in vec2 vUv; in float vShape; in float vPhase; in float vHist;
uniform float uBuild;
out vec4 o;
void main() {
  if (vHist <= 0.0 || vPhase > uBuild + 0.0005) discard;
  float r = length(vUv), cov;
  if (vShape < 0.5) cov = smoothstep(0.42, 0.32, r) + 0.5 * exp(-r * r * 7.0);
  else if (vShape < 1.5) cov = smoothstep(0.1, 0.0, abs(r - 0.8)) + 0.12 * exp(-r * r * 3.0);
  else if (vShape < 2.5) { float m = max(abs(vUv.x), abs(vUv.y)); cov = smoothstep(0.5, 0.4, m) + 0.3 * exp(-r * r * 5.0); }
  else cov = exp(-r * r * 5.5);
  cov = clamp(cov, 0.0, 1.0) * (1.0 - smoothstep(0.92, 1.0, r)) * smoothstep(vPhase, vPhase + 0.05, uBuild);
  if (cov < 0.004) discard;
  o = vColor * cov;
}`;

  const QUAD_VS = `#version 300 es
layout(location=0) in vec2 p;
out vec2 uv;
void main() { uv = p * 0.5 + 0.5; gl_Position = vec4(p, 0.0, 1.0); }`;

  const HAZE_FS = `#version 300 es
precision highp float;
in vec2 uv; out vec4 o;
uniform float uTime; uniform float uAspect; uniform float uPresence; uniform vec2 uCore;
uniform vec3 uBase; uniform vec3 uTint; uniform vec3 uTint2; uniform vec2 uScan; uniform float uSeed;
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7)) + uSeed) * 43758.5453); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
float fbm(vec2 p) { float s = 0.0, k = 0.5; for (int i = 0; i < 4; i++) { s += k * noise(p); p = p * 2.03 + 17.1; k *= 0.5; } return s; }
void main() {
  vec2 q = vec2((uv.x - 0.5) * uAspect, uv.y - 0.5), c = vec2((uCore.x - 0.5) * uAspect, uCore.y - 0.5);
  float rc = length(q - c);
  float a = fbm(q * 2.1 + vec2(uTime * 0.011, uTime * 0.006));
  float b = fbm(q * 4.4 - vec2(uTime * 0.019, -uTime * 0.009) + 5.0);
  float haze = smoothstep(0.34, 0.95, a * 0.7 + b * 0.45) * (0.5 + 0.5 * exp(-rc * rc * 2.6));
  vec3 col = uBase * 1.5 + uTint * haze * 0.11 + uTint2 * haze * b * 0.07 + uTint * 0.07 * exp(-rc * rc * 5.0);
  col += uTint * 0.14 * uScan.y * exp(-pow((uv.y - uScan.x) / 0.04, 2.0)) * (0.5 + 0.5 * b);
  o = vec4(col * uPresence, 1.0);
}`;

  const DRESS_FS = `#version 300 es
precision highp float;
in vec2 uv; out vec4 o;
uniform vec2 uSize; uniform float uDpr; uniform float uScanlines; uniform float uVignette; uniform float uVeil;
void main() {
  vec2 px = uv * uSize / uDpr;
  float line = uScanlines * (mod(floor(uv.y * uSize.y / uDpr), 3.0) >= 2.0 ? 0.1 : 0.0);
  vec2 d = (uv - vec2(0.5, 0.47)) * vec2(1.0, 1.08);
  float vig = uVignette * 0.6 * smoothstep(0.38, 0.86, length(d) * 1.25);
  float veil = uVeil * 0.7 * smoothstep(0.2, 0.75, length(uv - 0.5));
  float a = 1.0 - (1.0 - line) * (1.0 - vig) * (1.0 - veil);
  o = vec4(0.0, 0.0, 0.0, a);
}`;

  const ART_VS = COMMON + `
layout(location=0) in vec3 aPos;
layout(location=1) in vec2 aUv;
uniform float uSlot; uniform float uJointArt; uniform float uPhaseArt; uniform float uPlaceArt; uniform float uPartArt;
out vec2 vUv; out float vA;
void main() {
  float gain = 1.0;
  vec4 hA = vec4(1.0, 1.0, 0.0, 1.0), hB = vec4(0.0);
  if (uHistOn > 0.5 && uPartArt > -0.5) { hA = histA(uPartArt); hB = histB(uPartArt); }
  vec3 p = histMove(placed(moved(aPos, uSlot, uJointArt, gain), placeRow(uPlaceArt)), hA, hB, uPartArt);
  float ph = histPhase(uPhaseArt, hA, uPartArt);
  vUv = aUv; vA = uGlobalAlpha * histVis(hA, hB) * smoothstep(ph, ph + 0.1, uBuild);
  gl_Position = uVP * vec4(p, 1.0);
}`;
  const ART_FS = `#version 300 es
precision highp float;
in vec2 vUv; in float vA; out vec4 o;
uniform sampler2D uTex; uniform float uTime; uniform vec2 uViewport;
uniform vec2 uMask;   // x: 0 rectangle, 1 circle; y: the hole as a fraction of the radius
uniform vec4 uText;   // rgb: the light the renderer sets text in; a: 1 for text
void main() {
  if (vA <= 0.0) discard;
  vec4 c = texture(uTex, vUv);
  float edge;
  if (uMask.x > 0.5) {
    float r = length(vUv - 0.5) * 2.0;
    if (r > 1.0 || r < uMask.y) discard;
    edge = smoothstep(1.0, 0.96, r) * smoothstep(uMask.y, uMask.y + 0.03, r);
  } else {
    vec2 e = min(vUv, 1.0 - vUv);
    edge = smoothstep(0.0, 0.025, min(e.x, e.y));
  }
  // the image as projected light: faint scan texture, a little transparency, edges that fade
  float scan = 0.86 + 0.14 * step(1.0, mod(gl_FragCoord.y, 3.0));
  if (uText.a > 0.5) { float t = vA * c.a; if (t < 0.003) discard; o = vec4(uText.rgb * scan * t, t); return; }
  float a = vA * 0.82 * (0.7 + 0.3 * edge);
  o = vec4(c.rgb * scan * a, a);
}`;

  // ------------------------------------------------------------------------- GL helpers
  function compile(gl, type, src) {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s) + "\n" + src.split("\n").map((l, i) => (i + 1) + " " + l).join("\n"));
    return s;
  }
  function program(gl, vs, fs) {
    const p = gl.createProgram();
    gl.attachShader(p, compile(gl, gl.VERTEX_SHADER, vs));
    gl.attachShader(p, compile(gl, gl.FRAGMENT_SHADER, fs));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const u = {};
    const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < n; i++) {
      const info = gl.getActiveUniform(p, i);
      const name = info.name.replace(/\[0\]$/, "");
      u[name] = gl.getUniformLocation(p, info.name);
    }
    return { p, u };
  }

  // ------------------------------------------------------------------------- math
  const V = {
    sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
    add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]],
    mul: (a, s) => [a[0] * s, a[1] * s, a[2] * s],
    dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
    cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
    norm: (a) => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; },
    lerp: (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t],
  };
  function lookAt(eye, target, up) {
    const z = V.norm(V.sub(eye, target)), x = V.norm(V.cross(up, z)), y = V.cross(z, x);
    return [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -V.dot(x, eye), -V.dot(y, eye), -V.dot(z, eye), 1];
  }
  function perspective(fovDeg, aspect, near, far) {
    const f = 1 / Math.tan(fovDeg * Math.PI / 360), nf = 1 / (near - far);
    return [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0];
  }
  function mat4inv(m) {   // a general 4x4 inverse (column-major), or null
    const a = m, o = new Array(16);
    o[0] = a[5] * a[10] * a[15] - a[5] * a[11] * a[14] - a[9] * a[6] * a[15] + a[9] * a[7] * a[14] + a[13] * a[6] * a[11] - a[13] * a[7] * a[10];
    o[4] = -a[4] * a[10] * a[15] + a[4] * a[11] * a[14] + a[8] * a[6] * a[15] - a[8] * a[7] * a[14] - a[12] * a[6] * a[11] + a[12] * a[7] * a[10];
    o[8] = a[4] * a[9] * a[15] - a[4] * a[11] * a[13] - a[8] * a[5] * a[15] + a[8] * a[7] * a[13] + a[12] * a[5] * a[11] - a[12] * a[7] * a[9];
    o[12] = -a[4] * a[9] * a[14] + a[4] * a[10] * a[13] + a[8] * a[5] * a[14] - a[8] * a[6] * a[13] - a[12] * a[5] * a[10] + a[12] * a[6] * a[9];
    o[1] = -a[1] * a[10] * a[15] + a[1] * a[11] * a[14] + a[9] * a[2] * a[15] - a[9] * a[3] * a[14] - a[13] * a[2] * a[11] + a[13] * a[3] * a[10];
    o[5] = a[0] * a[10] * a[15] - a[0] * a[11] * a[14] - a[8] * a[2] * a[15] + a[8] * a[3] * a[14] + a[12] * a[2] * a[11] - a[12] * a[3] * a[10];
    o[9] = -a[0] * a[9] * a[15] + a[0] * a[11] * a[13] + a[8] * a[1] * a[15] - a[8] * a[3] * a[13] - a[12] * a[1] * a[11] + a[12] * a[3] * a[9];
    o[13] = a[0] * a[9] * a[14] - a[0] * a[10] * a[13] - a[8] * a[1] * a[14] + a[8] * a[2] * a[13] + a[12] * a[1] * a[10] - a[12] * a[2] * a[9];
    o[2] = a[1] * a[6] * a[15] - a[1] * a[7] * a[14] - a[5] * a[2] * a[15] + a[5] * a[3] * a[14] + a[13] * a[2] * a[7] - a[13] * a[3] * a[6];
    o[6] = -a[0] * a[6] * a[15] + a[0] * a[7] * a[14] + a[4] * a[2] * a[15] - a[4] * a[3] * a[14] - a[12] * a[2] * a[7] + a[12] * a[3] * a[6];
    o[10] = a[0] * a[5] * a[15] - a[0] * a[7] * a[13] - a[4] * a[1] * a[15] + a[4] * a[3] * a[13] + a[12] * a[1] * a[7] - a[12] * a[3] * a[5];
    o[14] = -a[0] * a[5] * a[14] + a[0] * a[6] * a[13] + a[4] * a[1] * a[14] - a[4] * a[2] * a[13] - a[12] * a[1] * a[6] + a[12] * a[2] * a[5];
    o[3] = -a[1] * a[6] * a[11] + a[1] * a[7] * a[10] + a[5] * a[2] * a[11] - a[5] * a[3] * a[10] - a[9] * a[2] * a[7] + a[9] * a[3] * a[6];
    o[7] = a[0] * a[6] * a[11] - a[0] * a[7] * a[10] - a[4] * a[2] * a[11] + a[4] * a[3] * a[10] + a[8] * a[2] * a[7] - a[8] * a[3] * a[6];
    o[11] = -a[0] * a[5] * a[11] + a[0] * a[7] * a[9] + a[4] * a[1] * a[11] - a[4] * a[3] * a[9] - a[8] * a[1] * a[7] + a[8] * a[3] * a[5];
    o[15] = a[0] * a[5] * a[10] - a[0] * a[6] * a[9] - a[4] * a[1] * a[10] + a[4] * a[2] * a[9] + a[8] * a[1] * a[6] - a[8] * a[2] * a[5];
    const det = a[0] * o[0] + a[1] * o[4] + a[2] * o[8] + a[3] * o[12];
    if (!det) return null;
    for (let i = 0; i < 16; i++) o[i] /= det;
    return o;
  }
  function mat4mul(a, b) {
    const o = new Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) {
      let s = 0;
      for (let k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k];
      o[c * 4 + r] = s;
    }
    return o;
  }
  function project(m, p) {
    const x = m[0] * p[0] + m[4] * p[1] + m[8] * p[2] + m[12], y = m[1] * p[0] + m[5] * p[1] + m[9] * p[2] + m[13];
    const w = m[3] * p[0] + m[7] * p[1] + m[11] * p[2] + m[15];
    return w > 1e-6 ? [x / w, y / w, w] : null;
  }
  function axisMatrix(axis, angle, pivot, offset) {
    const [x, y, z] = V.norm(axis), c = Math.cos(angle), s = Math.sin(angle), t = 1 - c;
    const r = [t * x * x + c, t * x * y + s * z, t * x * z - s * y, 0,
               t * x * y - s * z, t * y * y + c, t * y * z + s * x, 0,
               t * x * z + s * y, t * y * z - s * x, t * z * z + c, 0, 0, 0, 0, 1];
    // translate(pivot + offset) * R * translate(-pivot)
    const rp = [r[0] * pivot[0] + r[4] * pivot[1] + r[8] * pivot[2], r[1] * pivot[0] + r[5] * pivot[1] + r[9] * pivot[2],
                r[2] * pivot[0] + r[6] * pivot[1] + r[10] * pivot[2]];
    r[12] = pivot[0] - rp[0] + offset[0]; r[13] = pivot[1] - rp[1] + offset[1]; r[14] = pivot[2] - rp[2] + offset[2];
    return r;
  }
  const ease = (k) => k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
  function rng(seed) { let s = (seed >>> 0) || 1; return () => { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; }; }

  // ------------------------------------------------------------------------- the hologram
  function Hologram(canvas, geo, options) {
    this.canvas = canvas; this.geo = geo; this.opt = options;
    // not multisampled here: the light view draws its lines as it always has (multisampling them tripled a large
    // world's frame time); the solid view draws into a multisampled framebuffer of its own (solidTarget)
    const gl = canvas.getContext("webgl2", { antialias: false, premultipliedAlpha: true, alpha: true, preserveDrawingBuffer: true });
    if (!gl) throw new Error("WebGL2 is not available in this browser.");
    this.gl = gl;
    // one step of the solid view's 24-bit depth buffer, as clip z per w (depthSteps: how many each part sits forward)
    this.depthUnit = Math.pow(2, 1 - 24);
    this.programs = {
      line: program(gl, LINE_VS, LINE_FS), fill: program(gl, FILL_VS, FILL_FS), point: program(gl, POINT_VS, POINT_FS),
      haze: program(gl, QUAD_VS, HAZE_FS), dress: program(gl, QUAD_VS, DRESS_FS), art: program(gl, ART_VS, ART_FS),
      // the copies' surfaces in one draw where the browser can (WEBGL_multi_draw), else a draw a construct
      solid: program(gl, (this.md = gl.getExtension("WEBGL_multi_draw"))
        ? SOLID_VS.replace("#version 300 es\n", "#version 300 es\n#extension GL_ANGLE_multi_draw : require\n#define MULTI 1\n") : SOLID_VS, SOLID_FS),
    };
    this.R = Math.max(geo.bounds.radius, 1e-3);
    this.C = geo.bounds.center;
    this.ground = geo.bounds.min[1];
    this.top = geo.bounds.max[1];
    this.seed = (geo.provenance && geo.scene_sha256) ? parseInt(geo.scene_sha256.slice(0, 8), 16) : 7;
    this.buildEnvironment();
    this.upload();
    this.schedule = this.buildSchedule();
    this.camera = this.cameraFor(options.view || "hero");
  }

  // a stand-in for the history texture on a page without history (the samplers always have a texture)
  Hologram.prototype.noHistTex = function () {
    if (this._noHist) return this._noHist;
    const gl = this.gl, tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    const one = new Float32Array(1280 * 4); one.set([1, 1, 0, 1]);   // every part present, nothing lit
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 1280, 1, 0, gl.RGBA, gl.FLOAT, one);
    this._noHist = tex;
    return tex;
  };
  // the history texture (history.js writes it): two texels per part, 640 parts to a row (1280 texels, as the styles')
  Hologram.prototype.histUpload = function (rows) {
    const gl = this.gl, n = this.geo.parts.length, h = Math.max(1, Math.ceil(n / 640));
    const data = new Float32Array(1280 * h * 4);
    data.set(rows.subarray(0, Math.min(rows.length, data.length)));
    if (!this.hst.tex) {
      this.hst.tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, this.hst.tex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 1280, h, 0, gl.RGBA, gl.FLOAT, data);
    } else {
      gl.bindTexture(gl.TEXTURE_2D, this.hst.tex);
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 1280, h, gl.RGBA, gl.FLOAT, data);
    }
  };

  Hologram.prototype.buildEnvironment = function () {
    // the survey grid and the optional projector: geometry of the presentation, not the object
    const g = this.geo, at = g.presentation.atmosphere, styles = g.styles.map((s) => s.slice());
    const parts = g.parts;
    const extra = [], extraPts = [];
    const lines = [], points = [];   // the environment's own; the object's come first (a world's may be a Float32Array)
    const add = (style) => { styles.push(style); return styles.length - 1; };
    // a hovering subject keeps its survey ground below it (presentation.float)
    const R = this.R, cx = this.C[0], cz = this.C[2], y = this.ground - (g.presentation.float || 0) - 0.0005;
    // everything drawn here lies in this box (the object's bounds, grown by the grid and the projector below): the
    // depth range starts at its nearest point when the eye is outside it (matrices), never cutting what is drawn
    const box = [g.bounds.min.slice(), g.bounds.max.slice()];
    const grow = (x0, y0, z0, x1, y1, z1) => { box[0] = [Math.min(box[0][0], x0), Math.min(box[0][1], y0), Math.min(box[0][2], z0)];
      box[1] = [Math.max(box[1][0], x1), Math.max(box[1][1], y1), Math.max(box[1][2], z1)]; };
    grow(cx, y, cz, cx, y, cz);
    if (at.grid) {
      const span = Math.max(g.bounds.max[0] - g.bounds.min[0], g.bounds.max[2] - g.bounds.min[2], R) * 2.6;
      const raw = span / 14, p10 = Math.pow(10, Math.floor(Math.log10(raw)));
      const step = [1, 2, 5, 10].map((m) => m * p10).find((s) => s >= raw) || raw;
      const n = Math.min(40, Math.ceil(span / step / 2));
      grow(cx - n * step, y, cz - n * step, cx + n * step, y, cz + n * step);
      const sMinor = add([7, 0.16, 0.7, 0, 0, 3, -1, -1, 0]), sMajor = add([7, 0.3, 0.8, 0, 0, 2, -1, -1, 0]);
      for (let i = -n; i <= n; i++) {
        const s = i % 5 === 0 ? sMajor : sMinor;
        lines.push(cx + i * step, y, cz - n * step, cx + i * step, y, cz + n * step, s, 0, 0);
        lines.push(cx - n * step, y, cz + i * step, cx + n * step, y, cz + i * step, s, 0, 0);
      }
    }
    if (at.projector) {
      // an emitter below the object: rings, a light cone to its footprint, rising motes
      const base = y - 0.06 * R; grow(cx - 0.3 * R, base, cz - 0.3 * R, cx + 0.3 * R, base, cz + 0.3 * R);
      const ring = add([0, 0.85, 1.4, 2.4, 0, 0, -1, -1, 0]), ray = add([4, 0.22, 0.7, 0.6, 0, 1, -1, -1, 0]);
      const rr = [0.12, 0.2, 0.3].map((k) => k * R), N = 48;
      for (const r of rr) for (let i = 0; i < N; i++) {
        const a0 = 2 * Math.PI * i / N, a1 = 2 * Math.PI * (i + 1) / N;
        lines.push(cx + r * Math.cos(a0), base, cz + r * Math.sin(a0), cx + r * Math.cos(a1), base, cz + r * Math.sin(a1), ring, 0, 0);
      }
      const fw = (g.bounds.max[0] - g.bounds.min[0]) / 2, fd = (g.bounds.max[2] - g.bounds.min[2]) / 2;
      for (let i = 0; i < 18; i++) {
        const a = 2 * Math.PI * i / 18;
        lines.push(cx + 0.1 * R * Math.cos(a), base, cz + 0.1 * R * Math.sin(a), cx + fw * Math.cos(a), y, cz + fd * Math.sin(a), ray, 0, 0);
      }
      const mote = add([4, 0.7, 0, 0, 0, 0, -1, -1, 0]);
      const r = rng(this.seed);
      for (let i = 0; i < 90; i++) {
        const a = 2 * Math.PI * r(), d = Math.sqrt(r()) * Math.max(fw, fd) * 0.9;
        points.push(cx + d * Math.cos(a), y, cz + d * Math.sin(a), 2.6 + 2 * r(), mote, 3, 0);
      }
      this.moteStyle = mote;
    }
    this.drawnBox = box;
    const joined = (a, b) => { const out = new Float32Array(a.length + b.length); out.set(a); out.set(b, a.length); return out; };
    this.styles = styles; this.allLines = joined(g.lines, lines); this.allPoints = joined(g.points, points);
    this.objectLines = g.lines.length / 9; this.envLines = lines.length / 9;
  };

  Hologram.prototype.upload = function () {
    const gl = this.gl, g = this.geo;
    // styles texture: 5 texels per style (the fifth: in a world, the placement the style's part belongs to)
    const st = new Float32Array(Math.ceil(this.styles.length / 256) * 256 * 20);   // whole rows of 256 records
    const placeIx = this.placeIndex();
    this.styles.forEach((s, i) => {
      const part = s[6] >= 0 ? g.parts[s[6]] : null;
      // a part's own colour: in the solid view always; in the light view only where the geometry says it is light
      // (or recorded data). Older geometry without style_light drew it everywhere, and still does
      const own = g.style_colors && g.style_colors[i] ? hex(g.style_colors[i]) : [-1, -1, -1];
      const lit = own[0] >= 0 && (!g.style_light || g.style_light[i]) ? own : [-1, -1, -1];
      const pl = part && part.placement !== undefined && placeIx[part.placement] !== undefined ? placeIx[part.placement] : -1;
      st.set([s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7], s[8],
              // the role's code carries the part's depth steps (depthSteps) as 64ths: its whole number is unchanged
              part ? provCode(part) : 2, (part ? ROLE_CODE[part.role] : 6) + depthSteps(part, s[6]) / 64,
              (this.moteStyle === i) ? 1 : 0, s.length > 9 ? s[9] : -1, lit[0], lit[1], lit[2], pl, own[0], own[1], own[2]], i * 20);
    });
    this.styleTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, this.styleTex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 1280, st.length / 5120, 0, gl.RGBA, gl.FLOAT, st);
    this.styleBuf = st; this.styleOrig = st.slice();   // Finish previews a colour by rewriting the solid colour slots

    const corner = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, corner);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, -1, 0, 1, 1, -1, 1, 1]), gl.STATIC_DRAW);
    const sprite = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, sprite);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, -1, 1, 1, -1, 1, 1]), gl.STATIC_DRAW);

    this.lineVao = gl.createVertexArray();
    gl.bindVertexArray(this.lineVao);
    gl.bindBuffer(gl.ARRAY_BUFFER, corner);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const lb = gl.createBuffer();
    this.lineBuf = lb;
    gl.bindBuffer(gl.ARRAY_BUFFER, lb);
    gl.bufferData(gl.ARRAY_BUFFER, this.allLines, gl.STATIC_DRAW);
    [[1, 3, 0], [2, 3, 12], [3, 1, 24], [4, 2, 28]].forEach(([loc, n, off]) => {
      gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, n, gl.FLOAT, false, 36, off); gl.vertexAttribDivisor(loc, 1);
    });

    this.fillVao = gl.createVertexArray();
    gl.bindVertexArray(this.fillVao);
    const fb = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, fb);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(g.fills), gl.STATIC_DRAW);
    this.fillBuf = fb;
    [[0, 3, 0], [1, 1, 12], [2, 1, 16]].forEach(([loc, n, off]) => { gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, n, gl.FLOAT, false, 20, off); });
    this.fillCount = g.fills.length / 5;

    // the solid view's surfaces, when the page carries them (construct build): positions over the solids' box,
    // normals, the part's style and its build phase, indexed; glass after the rest
    const sd = window.HOLOGRAM_SOLID;
    this.solid = null;
    // a construct placed many times in a world (world.instanced_solid): its surfaces once, in its own frame, and
    // its copies as per-instance attributes, as the lines' (one draw for all its copies)
    const bytes = (b64) => { if (typeof b64 !== "string") return b64; const t = atob(b64), u = new Uint8Array(t.length); for (let i = 0; i < t.length; i++) u[i] = t.charCodeAt(i); return u; };
    const surfaces = (d) => {
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      [["pos", 0, 3, gl.UNSIGNED_SHORT, true], ["nrm", 1, 3, gl.BYTE, true], ["sty", 2, 1, gl.UNSIGNED_SHORT, false],
       ["pha", 3, 1, gl.UNSIGNED_SHORT, true]].forEach(([k, loc, n, type, norm]) => {
        const b = gl.createBuffer();
        gl.bindBuffer(gl.ARRAY_BUFFER, b);
        gl.bufferData(gl.ARRAY_BUFFER, bytes(d[k]), gl.STATIC_DRAW);
        gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, n, type, norm, k === "nrm" ? 4 : 0, 0);
      });
      const ib = gl.createBuffer();
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ib);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, bytes(d.idx), gl.STATIC_DRAW);
      const out = { vao, opaque: d.opaque, clear: d.clear, type: d.wide ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT, size: d.wide ? 4 : 2,
                    lo: d.lo, span: [0, 1, 2].map((a) => Math.max(d.hi[a] - d.lo[a], 1e-9)) };
      if (g.world) {   // a world's surfaces by placement (each placement's own run, opaque then glass): what culling skips
        const idx = d.wide ? new Uint32Array(bytes(d.idx).buffer) : new Uint16Array(bytes(d.idx).buffer);
        const sty = new Uint16Array(bytes(d.sty).buffer), pl = this.pieceOf();
        out.runs = { opaque: this.runsOf((i) => pl(sty[idx[3 * i]]), d.opaque / 3, 0),
                     clear: this.runsOf((i) => pl(sty[idx[3 * i]]), d.clear / 3, d.opaque / 3) };
      }
      return out;
    };
    // the constructs a world places many times (world.instanced_solid): every one's surfaces in one indexed buffer
    // (positions in its own frame), its copies in a table, and a list of draws (a construct's opaque surfaces, then
    // its glass): one multi-draw for all, each copy an instance
    const instSolid = (groups) => {
      const P = [], N = [], S = [], H = [], X = [], rows = [], draws = { opaque: [], clear: [] };
      for (const d of groups) {
        const pos = new Uint16Array(bytes(d.pos).buffer), nrm = new Int8Array(bytes(d.nrm).buffer);
        const sty = new Uint16Array(bytes(d.sty).buffer), pha = new Uint16Array(bytes(d.pha).buffer);
        const idx = d.wide ? new Uint32Array(bytes(d.idx).buffer) : new Uint16Array(bytes(d.idx).buffer);
        const vOff = P.length / 3, span = [0, 1, 2].map((a) => d.hi[a] - d.lo[a]), base = rows.length / 16;
        for (let i = 0; i < d.vertices; i++) {
          for (let a = 0; a < 3; a++) P.push(d.lo[a] + pos[3 * i + a] / 65535 * span[a]);
          N.push(nrm[4 * i], nrm[4 * i + 1], nrm[4 * i + 2], 0); S.push(sty[i]); H.push(pha[i]);
        }
        for (const [kind, from, n] of [["opaque", 0, d.opaque], ["clear", d.opaque, d.clear]]) {
          if (!n) continue;
          draws[kind].push({ offset: X.length * 4, count: n, copies: d.copies.length, base });
          for (let i = from; i < from + n; i++) X.push(idx[i] + vOff);
        }
        for (const c of d.copies) rows.push(c[0], c[1], c[2], c[9], c[3], c[4], c[5], c[10], c[6], c[7], c[8], c[11], c[12], c[13], c[14], 0);
      }
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      [[new Float32Array(P), 0, 3, gl.FLOAT, false, 0], [new Int8Array(N), 1, 3, gl.BYTE, true, 4],
       [new Uint16Array(S), 2, 1, gl.UNSIGNED_SHORT, false, 0], [new Uint16Array(H), 3, 1, gl.UNSIGNED_SHORT, true, 0]].forEach(([data, loc, n, type, norm, stride]) => {
        gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
        gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
        gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, n, type, norm, stride, 0);
      });
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(X), gl.STATIC_DRAW);
      const list = (ds) => ({ n: ds.length, counts: new Int32Array(ds.map((x) => x.count)), offsets: new Int32Array(ds.map((x) => x.offset)),
                              copies: new Int32Array(ds.map((x) => x.copies)), total: ds.reduce((t, x) => t + x.count * x.copies, 0) });
      const bases = draws.opaque.concat(draws.clear).map((x) => [x.base, 0, 0, 0]).flat();
      return { vao, table: this.instTex(rows, 4, rows.length / 4), bases: this.instTex(bases, 4, Math.max(1, bases.length / 4)),
               opaque: list(draws.opaque), clear: list(draws.clear) };
    };
    const setupSolid = () => {
      if (sd && (sd.vertices || (sd.instanced || []).length)) {
        this.solid = { main: sd.vertices ? surfaces(sd) : null, inst: (sd.instanced || []).length ? instSolid(sd.instanced) : null };
        this.solid.opaque = (this.solid.main ? this.solid.main.opaque : 0) + (this.solid.inst ? this.solid.inst.opaque.total : 0);
      }
    };
    // a world in pieces: its surfaces once every piece is in (loadPieces)
    if (piecesPending() && sd && sd.pieces) this.solidPending = setupSolid; else setupSolid();

    this.pointVao = gl.createVertexArray();
    gl.bindVertexArray(this.pointVao);
    gl.bindBuffer(gl.ARRAY_BUFFER, sprite);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const pb = gl.createBuffer();
    this.pointBuf = pb;
    gl.bindBuffer(gl.ARRAY_BUFFER, pb);
    gl.bufferData(gl.ARRAY_BUFFER, this.allPoints, gl.STATIC_DRAW);
    [[1, 3, 0], [2, 1, 12], [3, 1, 16], [4, 1, 20], [5, 1, 24]].forEach(([loc, n, off]) => {
      gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, n, gl.FLOAT, false, 28, off); gl.vertexAttribDivisor(loc, 1);
    });
    this.pointCount = this.allPoints.length / 7;
    this.pieces();

    // the constructs a world places many times (world.instanced): every one's lines, fills and points in a texture
    // a kind, and a table of copies; one draw a kind for every copy of every one (the shaders' copyOf)
    this.instCount = { line: 0, fill: 0, point: 0 };
    this.inst = null;
    const groups = g.instanced || [];
    if (groups.length) {
      const L = [], F = [], P = [], rows = [];
      let lo = 0, fo = 0, po = 0;
      for (const grp of groups) {
        const nl = grp.lines.length / 9, nf = grp.fills.length / 5, np = grp.points.length / 7;
        for (const c of grp.copies) {
          rows.push(c[0], c[1], c[2], c[9], c[3], c[4], c[5], c[10], c[6], c[7], c[8], c[11], c[12], c[13], c[14], 0,
                    lo, nl, this.instCount.line, c[15] || 0, fo, nf, this.instCount.fill, (c[16] || 0) / 3,
                    po, np, this.instCount.point, c[17] || 0, 0, 0, 0, 0, 0, 0, 0, 0);
          this.instCount.line += nl; this.instCount.fill += nf; this.instCount.point += np;
        }
        for (let i = 0; i < grp.lines.length; i++) L.push(grp.lines[i]);
        for (let i = 0; i < grp.fills.length; i++) F.push(grp.fills[i]);
        for (let i = 0; i < grp.points.length; i++) P.push(grp.points[i]);
        lo += nl; fo += nf; po += np;
      }
      const fillRec = [];   // a fill vertex in two texels: x, y, z, style | phase
      for (let i = 0; i < F.length; i += 5) fillRec.push(F[i], F[i + 1], F[i + 2], F[i + 3], F[i + 4], 0, 0, 0);
      this.inst = { copies: rows.length / 36, table: this.instTex(rows, 36, rows.length / 36), line: this.instTex(L, 9, L.length / 9),
                    fill: this.instTex(fillRec, 8, fillRec.length / 8), point: this.instTex(P, 7, P.length / 7) };
      this.inst.cornerVao = gl.createVertexArray();
      gl.bindVertexArray(this.inst.cornerVao);
      gl.bindBuffer(gl.ARRAY_BUFFER, corner); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      this.inst.spriteVao = gl.createVertexArray();
      gl.bindVertexArray(this.inst.spriteVao);
      gl.bindBuffer(gl.ARRAY_BUFFER, sprite); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      this.inst.emptyVao = gl.createVertexArray();
    }

    this.quadVao = gl.createVertexArray();
    gl.bindVertexArray(this.quadVao);
    const qb = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, qb);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);

    // artwork: only supplied, hash-checked bytes the build embedded; otherwise an empty slot.
    // Labels: text the renderer sets itself from the facts, in its own font, as light.
    this.art = [];
    const assets = (window.HOLOGRAM_ASSETS || {});
    const quad = (c, uv) => {
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      const b = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, b);
      const d = [];
      for (const i of [0, 1, 2, 0, 2, 3]) d.push(c[i][0], c[i][1], c[i][2], uv[i][0], uv[i][1]);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(d), gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 20, 0);
      gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 20, 12);
      return vao;
    };
    const UV = [[0, 0], [1, 0], [1, 1], [0, 1]];
    for (const lb of g.labels || []) {
      const c = lb.corners, wm = Math.hypot(...V.sub(c[1], c[0])), hm = Math.hypot(...V.sub(c[3], c[0]));
      if (!(wm > 0 && hm > 0)) continue;
      const W = 1024, H = Math.max(16, Math.min(1024, Math.round(W * hm / wm)));
      const cv = document.createElement("canvas"); cv.width = W; cv.height = H;
      const x = cv.getContext("2d");
      const weight = lb.role === "title" ? "600 " : lb.role === "creator" ? "500 " : "400 ";
      let size = H * 0.7;
      const font = (sz) => weight + sz.toFixed(1) + "px ui-sans-serif, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif";
      x.font = font(size);
      const tw = x.measureText(lb.text).width;
      if (tw > W * 0.94) { size *= W * 0.94 / tw; x.font = font(size); }
      x.fillStyle = "#ffffff"; x.textBaseline = "middle";
      x.textAlign = lb.align === "left" ? "left" : lb.align === "right" ? "right" : "center";
      x.fillText(lb.text, lb.align === "left" ? W * 0.03 : lb.align === "right" ? W * 0.97 : W / 2, H * 0.54);
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, cv);
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      this.art.push({ vao: quad(c, UV), phase: lb.phase, part: lb.part, tex, ready: true, text: true,
                      certainty: lb.certainty, slot: lb.motion_slot, joint: lb.joint, mask: [0, 0] });
    }
    for (const a of g.artwork || []) {
      const vao = quad(a.corners, a.uv);
      const entry = { vao, phase: a.phase, part: a.part, tex: null, ready: false,
                      slot: a.motion_slot !== undefined ? a.motion_slot : -1, joint: a.joint !== undefined ? a.joint : -1,
                      mask: [a.mask === "circle" ? 1 : 0, a.inner_ratio || 0] };
      if (assets[a.asset_id]) {
        const img = new Image();
        let done;
        entry.loading = new Promise((res) => { done = res; });
        img.onerror = () => done();
        img.onload = () => {
          entry.tex = gl.createTexture();
          gl.bindTexture(gl.TEXTURE_2D, entry.tex);
          gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
          gl.generateMipmap(gl.TEXTURE_2D);
          gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
          entry.ready = true;
          done();
        };
        img.src = assets[a.asset_id];
      }
      this.art.unshift(entry);
    }
    gl.bindVertexArray(null);
  };

  // ------------------------------------------------------------------------- time
  Hologram.prototype.assemblyTimes = function () {
    const asm = this.geo.animation.assembly;
    if (this.opt.reduced || asm.style === "cut") return { ghost: 0, collapse: 0, build: 0, settle: 0, end: 0 };
    const ghost = asm.interference && asm.style === "ceremony" ? 0.9 : 0, collapse = ghost ? 0.35 : 0;
    const build = Math.max(0.2, asm.seconds), settle = asm.style === "ceremony" ? 1.1 : 0.4;
    return { ghost, collapse, build, settle, end: ghost + collapse + build + settle };
  };

  Hologram.prototype.buildSchedule = function () {
    // the idle life: a deterministic sequence of events after assembly
    const idle = this.geo.animation.idle, out = [];
    if (this.opt.reduced || idle.life === "off" || !idle.events.length) return out;
    const r = rng(this.seed ^ 0x9e3779b9);
    const calm = idle.life === "calm";
    let t = this.openTimes().end + 1.2;
    let last = "";
    for (let i = 0; i < 400 && t < 3600; i++) {
      let kind = idle.events[Math.floor(r() * idle.events.length)];
      if (kind === last && idle.events.length > 1) kind = idle.events[(idle.events.indexOf(kind) + 1) % idle.events.length];
      last = kind;
      const dur = EVENT_SECONDS[kind];
      const lo = r();
      const band = [0.15 + 0.6 * r(), 0];
      band[1] = Math.min(1, band[0] + 0.08 + 0.15 * r());
      const axis = r() < 0.5 ? [1, 0, 0] : [0, 0, 1];
      out.push({ kind, t0: t, dur, strength: idle.strength * (calm ? 0.6 : 1) * (0.75 + 0.25 * lo), band, axis, seed: r() * 100 });
      const gap = idle.cadence[0] + (idle.cadence[1] - idle.cadence[0]) * r();
      t += dur + gap * (calm ? 2 : 1);
    }
    return out;
  };

  Hologram.prototype.state = function (t) {
    const g = this.geo, at = this.assemblyTimes(), s = { build: 2, ghost: 0, stabilise: 0, globalAlpha: 1, event: [0, 0, 0, 0], eventP: [0, 0, 0, 0], scan: [0, 0] };
    if (t < at.end) {
      if (t < at.ghost) { s.ghost = 1; s.build = 2; s.globalAlpha = 0.18 + 0.1 * Math.sin(t * 40) * Math.sin(t * 7); }
      else if (t < at.ghost + at.collapse) { const k = (t - at.ghost) / at.collapse; s.ghost = 1 - k; s.build = 2; s.globalAlpha = 0.2 * (1 - k); }
      else if (t < at.ghost + at.collapse + at.build) { const k = (t - at.ghost - at.collapse) / at.build; s.build = k; s.scan = [k * 1.05, 0.6]; }
      else { const k = (t - at.ghost - at.collapse - at.build) / at.settle; s.build = 2; s.stabilise = Math.exp(-3.5 * k) * (1 - k); }
    }
    for (const e of this.schedule) {
      if (t >= e.t0 && t < e.t0 + e.dur) {
        const p = (t - e.t0) / e.dur;
        s.event = [EVENT_CODE[e.kind], p, e.strength, e.seed];
        if (e.kind === "glitch" || e.kind === "tear") s.eventP = [e.band[0], e.band[1], 0, 0];
        else if (e.kind === "sweep" || e.kind === "brownout") s.eventP = [e.axis[0], e.axis[1], e.axis[2], 0];
        else if (e.kind === "propagate") { const c = this.identityCentre(); s.eventP = [c[0], c[1], c[2], 0]; }
        if (e.kind === "scan") s.scan = [p * 1.25 - 0.12, 0.5 * e.strength];
        break;
      }
      if (e.t0 > t) break;
    }
    s.life = this.opt.reduced || g.animation.idle.life === "off" ? 0 : 1;
    return s;
  };

  // articulations: after assembly the object opens, one order group after another, and holds
  Hologram.prototype.openTimes = function () {
    const arts = this.geo.articulations || [];
    const orders = [...new Set(arts.map((a) => a.order))].sort((a, b) => a - b);
    const start = this.assemblyTimes().end + (orders.length ? 0.6 : 0), per = 1.5;
    return { orders, start, end: start + orders.length * per };
  };
  Hologram.prototype.openAt = function (t) {
    if (this.opt.open !== null && this.opt.open !== undefined) return this.opt.open;
    if (this.opt.reduced) return this.geo.presentation.still_pose === "closed" ? 0 : 1;
    const o = this.openTimes();
    return o.end > o.start ? Math.max(0, Math.min(1, (t - o.start) / (o.end - o.start))) : 0;
  };
  Hologram.prototype.jointUniforms = function (u) {
    const arts = this.geo.articulations || [], joints = this.geo.joints || [];
    const I = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];
    const nj = Math.max(1, joints.length), mats = new Float32Array(nj * 16);
    for (let i = 0; i < nj; i++) mats.set(I, i * 16);
    const orders = [...new Set(arts.map((a) => a.order))].sort((a, b) => a - b), G = orders.length;
    const A = arts.map((a) => {
      const v = ease(Math.max(0, Math.min(1, (u * G - orders.indexOf(a.order)) / 0.85)));
      if (a.type === "hinge" || a.type === "turn") return axisMatrix(a.axis, a.amount * v * Math.PI / 180, a.pivot, [0, 0, 0]);
      const d = a.amount * v;
      return [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, a.axis[0] * d, a.axis[1] * d, a.axis[2] * d, 1];
    });
    // a later articulation rides on the earlier ones: the first in the chain is outermost
    joints.forEach((chain, j) => { mats.set(chain.reduce((M, i) => mat4mul(M, A[i]), I), j * 16); });
    return mats;
  };

  Hologram.prototype.identityCentre = function () {
    if (this._idc) return this._idc;
    const p = this.geo.parts.find((q) => q.role === "identity") || this.geo.parts[0];
    const b = p.instances[0];
    this._idc = [(b.min[0] + b.max[0]) / 2, (b.min[1] + b.max[1]) / 2, (b.min[2] + b.max[2]) / 2];
    return this._idc;
  };

  // motions and articulation chains as one float texture (no fixed count: a world carries many constructs'):
  // row r = 4 texels of a column-major matrix and a fifth holding the motion's gain
  Hologram.prototype.uploadPose = function (mot, joints) {
    const gl = this.gl, nm = mot.gains.length, nj = joints.length / 16;
    const pl = this.arranging() ? this.placeMats() : null, np = pl ? pl.gains.length : 0, rows = nm + nj + np;
    const padded = Math.ceil(Math.max(rows, 1) / 256) * 256;   // whole rows of 256 records, as the style texture
    const data = this._poseData && this._poseData.length === padded * 20 ? this._poseData : (this._poseData = new Float32Array(padded * 20));
    for (let r = 0; r < rows; r++) {
      const q = r - nm - nj;
      const src = r < nm ? mot.mats.subarray(r * 16, r * 16 + 16) : q < 0 ? joints.subarray((r - nm) * 16, (r - nm) * 16 + 16) : pl.mats.subarray(q * 16, q * 16 + 16);
      data.set(src, r * 20); data[r * 20 + 16] = r < nm ? mot.gains[r] : q < 0 ? 1 : pl.gains[q]; data[r * 20 + 17] = 0; data[r * 20 + 18] = 0; data[r * 20 + 19] = 0;
    }
    this.placeBase = pl ? nm + nj : -1;
    if (!this.poseTex || this._poseRows !== rows) {
      if (this.poseTex) gl.deleteTexture(this.poseTex);
      this.poseTex = gl.createTexture(); this._poseRows = rows;
      gl.bindTexture(gl.TEXTURE_2D, this.poseTex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 1280, padded / 256, 0, gl.RGBA, gl.FLOAT, data);
    } else {
      gl.bindTexture(gl.TEXTURE_2D, this.poseTex);
      gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 1280, padded / 256, gl.RGBA, gl.FLOAT, data);
    }
    this.poseJointBase = nm;
  };

  // ------------------------------------------------------------------------- arranging a world by hand
  // A world's placements can be moved and turned on the page (A): each is a rigid motion in the pose texture, applied
  // after its own joints, and what stands on it goes with it. The page only shows the change; whoever shows the page
  // (the Hermes plugin) saves it, and the world is checked and rebuilt from its own file.
  Hologram.prototype.placeIndex = function () {
    if (this._placeIx) return this._placeIx;
    const ix = {};
    ((this.geo.world && this.geo.world.placements) || []).forEach((r, i) => { ix[r.id] = i; });
    return (this._placeIx = ix);
  };
  Hologram.prototype.arranging = function () { return !!(this.arr && this.arr.on && this.geo.world); };
  Hologram.prototype.arrangeable = function (id) {
    const r = ((this.geo.world && this.geo.world.placements) || []).find((q) => q.id === id);
    return !!(r && !r.sky);
  };
  // a placement's motion as [R (3x3, row-major), t, turn]: its host's, then its own (about its pivot)
  Hologram.prototype.placeMotion = function (id, memo) {
    memo = memo || {};
    if (memo[id]) return memo[id];
    const r = this.geo.world.placements.find((q) => q.id === id);
    const host = r && r.on ? String(r.on).split("/")[0] : null;
    const base = host && host !== id ? this.placeMotion(host, memo) : { R: [[1, 0, 0], [0, 1, 0], [0, 0, 1]], t: [0, 0, 0], turn: 0 };
    const e = this.arr.edits[id];
    let out = base;
    if (e) {
      const a = e.turn * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
      const E = [[c, 0, s], [0, 1, 0], [-s, 0, c]], pv = [e.pivot[0], 0, e.pivot[1]];
      const Ep = [E[0][0] * pv[0] + E[0][2] * pv[2], pv[1], E[2][0] * pv[0] + E[2][2] * pv[2]];
      const et = [pv[0] + e.move[0] - Ep[0], e.move[1], pv[2] + e.move[2] - Ep[2]];
      const R = base.R, R2 = [0, 1, 2].map((i) => [0, 1, 2].map((j) => R[i][0] * E[0][j] + R[i][1] * E[1][j] + R[i][2] * E[2][j]));
      const Rt = [0, 1, 2].map((i) => R[i][0] * et[0] + R[i][1] * et[1] + R[i][2] * et[2]);
      out = { R: R2, t: [Rt[0] + base.t[0], Rt[1] + base.t[1], Rt[2] + base.t[2]], turn: base.turn + e.turn };
    }
    return (memo[id] = out);
  };
  Hologram.prototype.carriedBy = function (id, by) {   // whether `id` stands (perhaps through others) on `by`
    const recs = this.geo.world.placements;
    for (let k = 0, cur = id; k < 16 && cur; k++) {
      const r = recs.find((q) => q.id === cur);
      cur = r && r.on ? String(r.on).split("/")[0] : null;
      if (cur === by) return true;
    }
    return false;
  };
  Hologram.prototype.placeMats = function () {
    const recs = this.geo.world.placements, n = recs.length, mats = new Float32Array(n * 16), gains = new Float32Array(n);
    const memo = {}, sel = this.arr.sel;
    recs.forEach((r, i) => {
      const m = this.placeMotion(r.id, memo), R = m.R, t = m.t;
      mats.set([R[0][0], R[1][0], R[2][0], 0, R[0][1], R[1][1], R[2][1], 0, R[0][2], R[1][2], R[2][2], 0, t[0], t[1], t[2], 1], i * 16);
      const many = this.arr.multi && this.arr.multi.size > 1 && this.arr.multi.has(r.id);
      gains[i] = !sel ? 1 : r.id === sel || many ? 1.7 : this.carriedBy(r.id, sel) ? 1.3 : r.sky ? 1 : 0.42;
    });
    return { mats, gains };
  };
  Hologram.prototype.pivotOf = function (id) {   // where it turns: the middle of its footprint, as it was compiled
    const bs = this.framingBoxes(id, true);
    let lo0 = Infinity, hi0 = -Infinity, lo2 = Infinity, hi2 = -Infinity;
    for (const [a, b] of bs) { lo0 = Math.min(lo0, a[0]); hi0 = Math.max(hi0, b[0]); lo2 = Math.min(lo2, a[2]); hi2 = Math.max(hi2, b[2]); }
    return [(lo0 + hi0) / 2, (lo2 + hi2) / 2];
  };
  Hologram.prototype.rayAt = function (px, py, cw, ch) {
    const inv = this.lastVP && mat4inv(this.lastVP);
    if (!inv) return null;
    const nx = px / cw * 2 - 1, ny = 1 - py / ch * 2;
    const un = (z) => { const o = [0, 0, 0, 0];
      for (let i = 0; i < 4; i++) o[i] = inv[i] * nx + inv[4 + i] * ny + inv[8 + i] * z + inv[12 + i];
      return [o[0] / o[3], o[1] / o[3], o[2] / o[3]]; };
    const o = un(-1);
    return { o, d: V.norm(V.sub(un(1), o)) };
  };
  // a colour tried on the card's Finish before it is saved: the solid colour of every part `match(partIndex)` says
  // yes to (null: everything as built). Only the solid view's slots change; the light view keeps its palette
  Hologram.prototype.previewColours = function (match, rgb) {
    const gl = this.gl, st = this.styleBuf;
    if (!st || !this.styleTex) return false;
    st.set(this.styleOrig);
    if (match && rgb) this.styles.forEach((s, i) => { if (s[6] >= 0 && match(s[6])) st.set(rgb, i * 20 + 17); });
    gl.bindTexture(gl.TEXTURE_2D, this.styleTex);
    gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 1280, st.length / 5120, gl.RGBA, gl.FLOAT, st);
    return true;
  };
  // the nearest part under a point of the canvas: {id, point, radius} (double-click focuses the camera on it)
  Hologram.prototype.pickPart = function (px, py, cw, ch, keep) {
    const ray = this.rayAt(px, py, cw, ch);
    if (!ray) return null;
    const memo = {};
    let best = null;
    for (const [pi, p] of this.geo.parts.entries()) {
      if (p.sky || (p.shape === "points" && (p.role === "ornament" || p.certainty === "decorative"))) continue;
      if (keep && !keep(pi)) continue;
      if (this.periodPickable && !this.periodPickable(p)) continue;
      const m = p.placement && this.arranging() ? this.placeMotion(p.placement, memo) : null;
      let ro = ray.o, rd = ray.d;
      if (m) {
        const q = V.sub(ray.o, m.t), R = m.R;
        ro = [0, 1, 2].map((j) => R[0][j] * q[0] + R[1][j] * q[1] + R[2][j] * q[2]);
        rd = [0, 1, 2].map((j) => R[0][j] * ray.d[0] + R[1][j] * ray.d[1] + R[2][j] * ray.d[2]);
      }
      for (const b of p.instances) {
        let t0 = 0, t1 = Infinity;
        for (let k = 0; k < 3 && t0 <= t1; k++) {
          if (Math.abs(rd[k]) < 1e-12) { if (ro[k] < b.min[k] || ro[k] > b.max[k]) t0 = Infinity; continue; }
          let a = (b.min[k] - ro[k]) / rd[k], c = (b.max[k] - ro[k]) / rd[k];
          if (a > c) { const x = a; a = c; c = x; }
          t0 = Math.max(t0, a); t1 = Math.min(t1, c);
        }
        if (t0 <= t1 && t0 < Infinity && (!best || t0 < best.dist))
          best = { id: p.id, dist: t0, point: V.add(ray.o, V.mul(ray.d, t0)), radius: 0.5 * Math.hypot(b.max[0] - b.min[0], b.max[1] - b.min[1], b.max[2] - b.min[2]) };
      }
    }
    return best;
  };
  // the placements under a point of the canvas (CSS pixels), nearest first: [{id, dist, point}]
  Hologram.prototype.pickPlacements = function (px, py, cw, ch) {
    if (!this.lastVP || !this.geo.world) return [];
    const inv = mat4inv(this.lastVP);
    if (!inv) return [];
    const nx = px / cw * 2 - 1, ny = 1 - py / ch * 2;
    const un = (z) => { const v = [nx, ny, z, 1], o = [0, 0, 0, 0];
      for (let i = 0; i < 4; i++) o[i] = inv[i] * v[0] + inv[4 + i] * v[1] + inv[8 + i] * v[2] + inv[12 + i] * v[3];
      return [o[0] / o[3], o[1] / o[3], o[2] / o[3]]; };
    const o = un(-1), far = un(1), d = V.norm(V.sub(far, o));
    const memo = {}, best = {};
    for (const p of this.geo.parts) {
      if (!p.placement || p.sky || !this.arrangeable(p.placement)) continue;
      if (this.periodPickable && !this.periodPickable(p)) continue;
      if (p.shape === "points" && (p.role === "ornament" || p.certainty === "decorative")) continue;
      // the ray in the placement's frame as it was compiled (its motion undone)
      const m = this.arranging() ? this.placeMotion(p.placement, memo) : null;
      let ro = o, rd = d;
      if (m) {
        const q = V.sub(o, m.t), R = m.R;
        ro = [R[0][0] * q[0] + R[1][0] * q[1] + R[2][0] * q[2], R[0][1] * q[0] + R[1][1] * q[1] + R[2][1] * q[2], R[0][2] * q[0] + R[1][2] * q[1] + R[2][2] * q[2]];
        rd = [R[0][0] * d[0] + R[1][0] * d[1] + R[2][0] * d[2], R[0][1] * d[0] + R[1][1] * d[1] + R[2][1] * d[2], R[0][2] * d[0] + R[1][2] * d[1] + R[2][2] * d[2]];
      }
      for (const b of p.instances) {
        let t0 = 0, t1 = Infinity;
        for (let k = 0; k < 3 && t0 <= t1; k++) {
          if (Math.abs(rd[k]) < 1e-12) { if (ro[k] < b.min[k] || ro[k] > b.max[k]) t0 = Infinity; continue; }
          let a = (b.min[k] - ro[k]) / rd[k], c = (b.max[k] - ro[k]) / rd[k];
          if (a > c) { const x = a; a = c; c = x; }
          t0 = Math.max(t0, a); t1 = Math.min(t1, c);
        }
        if (t0 <= t1 && t0 < Infinity && (!best[p.placement] || t0 < best[p.placement].dist))
          best[p.placement] = { id: p.placement, dist: t0, point: V.add(o, V.mul(d, t0)) };
      }
    }
    return Object.values(best).sort((a, b) => a.dist - b.dist);
  };
  // how far a nudge moves a placement: steps grow with its size (a tenth of its largest side, at least one), so a
  // planet in a market square moves in steps you can see and a cup in steps you can place it by
  Hologram.prototype.stepScale = function (id) {
    let lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    for (const [a, b] of this.framingBoxes(id, true)) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], a[k]); hi[k] = Math.max(hi[k], b[k]); }
    const size = Math.max(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]);
    if (!(size > 10)) return 1;
    const raw = size / 10, mag = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / mag;
    return (f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10) * mag;
  };
  Hologram.prototype.bottomOf = function (id) {   // its lowest point, as it was compiled
    let lo = Infinity;
    for (const [a] of this.framingBoxes(id, true)) lo = Math.min(lo, a[1]);
    return lo === Infinity ? 0 : lo;
  };
  // what the pointer meets first, not counting `skip` (the placement being moved and what it carries): the top of
  // something flat (a floor, a deck, a roof, a table) to stand on, or a wall (side: true), which stops the ray: what is
  // behind a see-through wall is never where a thing is put. Nothing met: the ground.
  Hologram.prototype.surfaceAt = function (px, py, cw, ch, skip) {
    const ray = this.rayAt(px, py, cw, ch);
    if (!ray) return null;
    const memo = {};
    let best = null;
    for (const p of this.geo.parts) {
      if (p.sky || !p.placement || skip.has(p.placement) || p.shape === "points") continue;
      if (this.periodPresent && !this.periodPresent(p)) continue;
      const m = this.arranging() ? this.placeMotion(p.placement, memo) : null;
      let ro = ray.o, rd = ray.d;
      if (m) {
        const q = V.sub(ray.o, m.t), R = m.R;
        ro = [0, 1, 2].map((j) => R[0][j] * q[0] + R[1][j] * q[1] + R[2][j] * q[2]);
        rd = [0, 1, 2].map((j) => R[0][j] * ray.d[0] + R[1][j] * ray.d[1] + R[2][j] * ray.d[2]);
      }
      for (const b of p.instances) {
        let t0 = -Infinity, t1 = Infinity, axis = -1;
        for (let k = 0; k < 3; k++) {
          if (Math.abs(rd[k]) < 1e-12) { if (ro[k] < b.min[k] || ro[k] > b.max[k]) { t0 = Infinity; break; } continue; }
          let a = (b.min[k] - ro[k]) / rd[k], c = (b.max[k] - ro[k]) / rd[k];
          if (a > c) { const x = a; a = c; c = x; }
          if (a > t0) { t0 = a; axis = k; }
          t1 = Math.min(t1, c);
        }
        if (!(t0 <= t1) || t0 <= 0 || (best && t0 >= best.t)) continue;
        const dy = b.max[1] - b.min[1], flat = dy < 0.6 * Math.min(b.max[0] - b.min[0], b.max[2] - b.min[2]);
        const top = axis === 1 && rd[1] < 0 && flat;
        // a thin board seen edge-on is not a wall; anything with height is. Drawn lines (paths) have no surface: a
        // flat set of them may be stood on, but their box never stops the pointer as a wall (a van's body lines)
        if (!top && (dy < 0.05 || p.shape === "paths")) continue;
        best = { t: t0, point: V.add(ray.o, V.mul(ray.d, t0)), side: !top };
      }
    }
    if (!best && ray.d[1] < -1e-6) {   // the ground
      const t = (this.ground - ray.o[1]) / ray.d[1];
      if (t > 0) best = { t, point: V.add(ray.o, V.mul(ray.d, t)), side: false };
    }
    return best;
  };
  // the boxes of a placement's parts where it stands now (moved and turned while arranging), world space
  Hologram.prototype.placedBoxes = function (id, memo) {
    const m = this.arranging() ? this.placeMotion(id, memo) : null, out = [];
    for (const p of this.geo.parts) {
      if (p.placement !== id || p.sky || p.shape === "points") continue;
      for (const b of p.instances) {
        if (!m) { out.push([b.min, b.max, p.id]); continue; }
        const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
        for (let c = 0; c < 8; c++) {
          const v = [c & 1 ? b.max[0] : b.min[0], c & 2 ? b.max[1] : b.min[1], c & 4 ? b.max[2] : b.min[2]];
          for (let k = 0; k < 3; k++) {
            const w = m.R[k][0] * v[0] + m.R[k][1] * v[1] + m.R[k][2] * v[2] + m.t[k];
            lo[k] = Math.min(lo[k], w); hi[k] = Math.max(hi[k], w);
          }
        }
        out.push([lo, hi, p.id]);
      }
    }
    return out;
  };
  // what the chosen placement runs into where it is now: other placements' parts it interpenetrates by more than 2 cm
  // (not what it stands on, not what it carries, not the others moved with it): the names, a few at most
  Hologram.prototype.runsInto = function (id, skip) {
    const memo = {}, mine = this.placedBoxes(id, memo);
    if (!mine.length) return [];
    const lo = [0, 1, 2].map((k) => Math.min(...mine.map((b) => b[0][k]))), hi = [0, 1, 2].map((k) => Math.max(...mine.map((b) => b[1][k])));
    const bottom = lo[1], hits = new Map(), meet = (a, b) => [0, 1, 2].every((k) => Math.min(a[1][k], b[1][k]) - Math.max(a[0][k], b[0][k]) >
      Math.min(0.02, 0.3 * Math.min(a[1][k] - a[0][k], b[1][k] - b[0][k]) + 1e-4));   // thin parts meet by less
    for (const q of this.geo.world.placements) {
      if (q.id === id || q.sky || skip.has(q.id)) continue;
      for (const b of this.placedBoxes(q.id, memo)) {
        if (!meet([lo, hi], b) || Math.abs(b[1][1] - bottom) < 0.04) continue;   // its support is not in its way
        if (mine.some((m) => meet(m, b))) { hits.set(q.id, (hits.get(q.id) || 0) + 1); break; }
      }
      if (hits.size >= 4) break;
    }
    return [...hits.keys()].map((pid) => { const r = this.geo.world.placements.find((x) => x.id === pid); return String((r && (r.label || r.title)) || pid); });
  };
  // the changes as the world's file takes them: [{id, move, turn, pivot}], rounded, none that does nothing
  Hologram.prototype.arrangeChanges = function () {
    const out = [], r3 = (x) => Math.round(x * 1000) / 1000;
    for (const [id, e] of Object.entries((this.arr && this.arr.edits) || {})) {
      if (Math.hypot(e.move[0], e.move[1], e.move[2]) < 5e-4 && Math.abs(e.turn) < 0.05) continue;
      out.push({ id, move: e.move.map(r3), turn: Math.round(e.turn * 10) / 10, pivot: e.pivot.map(r3) });
    }
    return out;
  };

  Hologram.prototype.motionUniforms = function (t) {
    const nm = Math.max(1, (this.geo.motions || []).length);
    const mats = new Float32Array(nm * 16), gains = new Float32Array(nm).fill(1);
    for (let i = 0; i < nm; i++) mats.set([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1], i * 16);
    const still = this.opt.reduced;
    (this.geo.motions || []).forEach((m, i) => {
      if (still) return;
      const ph = 2 * Math.PI * (t / m.period + m.phase);
      let ang = 0, off = [0, 0, 0];
      if (m.type === "spin") ang = m.rpm * 2 * Math.PI / 60 * t + 2 * Math.PI * m.phase;
      else if (m.type === "swing") ang = m.degrees * Math.PI / 180 * Math.sin(ph);
      else if (m.type === "bob") off = V.mul(V.norm(m.axis), m.distance * Math.sin(ph));
      else if (m.type === "pulse") gains[i] = 1 + m.amount * 0.5 * (1 + Math.sin(ph));
      if (m.type !== "pulse") mats.set(axisMatrix(m.axis, ang, m.pivot, off), i * 16);
    });
    return { mats, gains };
  };

  // ------------------------------------------------------------------------- camera
  Hologram.prototype.viewSpec = function (id) {
    const g = this.geo, fr = g.presentation.framing;
    const builtin = { hero: { yaw: fr.yaw, pitch: fr.pitch, distance: 1 }, front: { yaw: 0, pitch: 6, distance: 1 },
      side: { yaw: 90, pitch: 6, distance: 1 }, back: { yaw: 180, pitch: 6, distance: 1 },
      top: { yaw: 0, pitch: 82, distance: 1 }, "three-quarter": { yaw: 38, pitch: 26, distance: 1 } };
    const custom = (g.presentation.views || []).find((v) => v.id === id);
    return custom ? Object.assign({ distance: 1 }, custom) : (builtin[id] || builtin.hero);
  };
  Hologram.prototype.targetOf = function (partId) {
    if (!partId) return this.C.slice();
    // a part, or in a world a whole placement (every part under `placement/`)
    let ps = this.geo.parts.filter((q) => q.id === partId);
    if (!ps.length) ps = this.geo.parts.filter((q) => q.id.startsWith(partId + "/"));
    if (!ps.length) return this.C.slice();
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    for (const p of ps) for (const b of p.instances) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], b.min[k]); hi[k] = Math.max(hi[k], b.max[k]); }
    return { c: [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2], r: 0.5 * Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]) };
  };
  Hologram.prototype.framingBoxes = function (partId, closed, currentPeriod) {
    // what a view must contain: every part's boxes, open too, except decorative clouds of points; `closed`:
    // the boxes as it stands, which the view is centred on (an opened door still fits, but does not pull it aside)
    if (currentPeriod) {
      // Never cache this selection: period/hypothesis switches change it, ghosts and transition remnants do not.
      // Unlike stock world framing, all present placements count (an absent neighbour must not make one "far").
      const boxes = [];
      for (const p of this.geo.parts) {
        if (p.sky || (this.periodPresent && !this.periodPresent(p))) continue;
        if (partId ? !(p.id === partId || p.placement === partId || p.id.startsWith(partId + "/")) :
          (p.shape === "points" && (p.role === "ornament" || p.certainty === "decorative"))) continue;
        for (const b of p.instances) {
          boxes.push([b.min, b.max]);
          if (!closed && b.open_min) boxes.push([b.open_min, b.open_max]);
        }
      }
      return boxes;
    }
    if (!this._boxes) {
      this._boxes = {}; this._shut = {};
      const all = [], shut = [];
      for (const p of this.geo.parts) {
        const own = p.instances.map((b) => [b.min, b.max]);
        const boxes = own.concat(p.instances.filter((b) => b.open_min).map((b) => [b.open_min, b.open_max]));
        this._boxes[p.id] = boxes; this._shut[p.id] = own;
        if (p.placement) {   // a world: each placement's boxes under its id, so a view can frame a whole construct
          (this._boxes[p.placement] = this._boxes[p.placement] || []).push(...boxes);
          (this._shut[p.placement] = this._shut[p.placement] || []).push(...own);
        }
        if (p.sky) continue;   // a world's sky (a planet far away) is never what a view fits
        if (!(p.shape === "points" && (p.role === "ornament" || p.certainty === "decorative"))) { all.push(...boxes); shut.push(...own); }
      }
      this._boxes["*"] = all.length ? all : [[this.geo.bounds.min, this.geo.bounds.max]];
      this._shut["*"] = shut.length ? shut : this._boxes["*"];
      // a world's whole view frames where its things are, not a far-off one: a placement farther from the rest than
      // three times their size (a planet set down a kilometre off) is drawn, and has its own view, but does not
      // pull every view out to empty ground between it and the square
      if (this.geo.world) {
        const far = this.farPlacements();
        if (far.size) {
          const keep = (p) => !p.sky && !far.has(p.placement) && !(p.shape === "points" && (p.role === "ornament" || p.certainty === "decorative"));
          const near = [], nearShut = [];
          for (const p of this.geo.parts) if (keep(p)) { near.push(...this._boxes[p.id]); nearShut.push(...this._shut[p.id]); }
          if (near.length) { this._boxes["*"] = near; this._shut["*"] = nearShut; }
        }
      }
    }
    const from = closed ? this._shut : this._boxes;
    return from[partId || "*"] || from["*"];
  };
  Hologram.prototype.farPlacements = function () {
    const box = {};
    for (const p of this.geo.parts) {
      if (p.sky || !p.placement) continue;
      const b = box[p.placement] = box[p.placement] || [[Infinity, Infinity, Infinity], [-Infinity, -Infinity, -Infinity]];
      for (const x of p.instances) for (let k = 0; k < 3; k++) { b[0][k] = Math.min(b[0][k], x.min[k]); b[1][k] = Math.max(b[1][k], x.max[k]); }
    }
    const ids = Object.keys(box), far = new Set();
    if (ids.length < 3) return far;
    const mid = (b) => [0, 1, 2].map((k) => (b[0][k] + b[1][k]) / 2), rad = (b) => 0.5 * Math.hypot(b[1][0] - b[0][0], b[1][1] - b[0][1], b[1][2] - b[0][2]);
    for (const id of ids) {
      const rest = [[Infinity, Infinity, Infinity], [-Infinity, -Infinity, -Infinity]];
      for (const o of ids) if (o !== id) for (let k = 0; k < 3; k++) { rest[0][k] = Math.min(rest[0][k], box[o][0][k]); rest[1][k] = Math.max(rest[1][k], box[o][1][k]); }
      const r = rad(rest), d = Math.hypot(...[0, 1, 2].map((k) => mid(box[id])[k] - mid(rest)[k]));
      if (r > 0 && d - rad(box[id]) > 3 * r) far.add(id);
    }
    return far.size < ids.length / 2 ? far : new Set();
  };
  Hologram.prototype.cameraFor = function (id, overrides) {
    // fit the silhouette as seen from this direction: project every box corner onto the camera's
    // axes and solve the distance that keeps all of them inside both fields of view, with margin
    // a view's own lens (`fov`, vertical degrees), else the house lens of 34 degrees every view had before 1.4
    const v = Object.assign({}, this.viewSpec(id), overrides), fr = this.geo.presentation.framing, fov = v.fov || 34;
    if (Array.isArray(v.target) && v.distance_m) {   // a camera saved where someone left it
      return { target: v.target.slice(), yaw: v.yaw || 0, pitch: v.pitch || 0, dist: v.distance_m, fov, focus: v.distance_m * 0.5,
               cut: this.cutaway(v, v.target, v.distance_m, null) };
    }
    const tid = v.target || (!overrides && id === "hero" ? fr.target : null), currentPeriod = v.fit === "current-period";
    const boxes = this.framingBoxes(tid, false, currentPeriod);
    // An empty period/target must not silently frame absent geometry or produce infinite camera coordinates.
    if (!boxes.length) return this.lastCamera ? Object.assign({}, this.lastCamera, { target: this.lastCamera.target.slice() }) :
      { target: [0, 0, 0], yaw: v.yaw, pitch: v.pitch, dist: 1, fov, focus: 0.5, cut: false };
    const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    for (const [a, b] of this.framingBoxes(tid, true, currentPeriod)) for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], a[k]); hi[k] = Math.max(hi[k], b[k]); }
    const target = [(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2];
    const y = v.yaw * Math.PI / 180, p = v.pitch * Math.PI / 180;
    const back = [Math.sin(y) * Math.cos(p), Math.sin(p), Math.cos(y) * Math.cos(p)];
    const right = V.norm(V.cross(Math.abs(v.pitch) > 88 ? [0, 0, -1] : [0, 1, 0], back)), up = V.cross(back, right);
    const aspect = this.aspect || 1.6, tanV = Math.tan(fov * Math.PI / 360), tanH = tanV * aspect, margin = 0.86;
    let dist = 1e-3;
    for (const [a, b] of boxes) for (let i = 0; i < 8; i++) {
      const c = [i & 1 ? b[0] : a[0], i & 2 ? b[1] : a[1], i & 4 ? b[2] : a[2]], d = V.sub(c, target);
      const x = Math.abs(V.dot(d, right)), yy = Math.abs(V.dot(d, up)), z = V.dot(d, back);
      dist = Math.max(dist, z + x / (tanH * margin), z + yy / (tanV * margin));
    }
    dist *= (fr.fit || 1) * (v.distance || 1) * (this.opt.zoom || 1);
    return { target, yaw: v.yaw, pitch: v.pitch, dist, fov, focus: 0.5 * Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]),
             cut: this.cutaway(v, target, dist, tid || null) };
  };
  Hologram.prototype.cutaway = function (v, target, dist, tid) {
    // whether the solid view may cut away what stands in front of a view's subject (the cut itself is in draw). A
    // view says so with "cutaway": true or false. Without it a construct cuts as it always has, and a world only when
    // the view looks into something: its target (not counting the target's own parts) or its camera stands under a
    // part of a placement, as a bench in a shed, a car under the pilotis or an eye in a room do. A view down a street
    // or across a market, from outside, keeps its foreground: the facades are what it is of.
    if (typeof v.cutaway === "boolean") return v.cutaway;
    if (!this.geo.world) return true;
    const key = [v.id, v.yaw, v.pitch, dist, target, tid].join(":");
    this._cuts = this._cuts || {};
    if (key in this._cuts) return this._cuts[key];
    const y = (v.yaw || 0) * Math.PI / 180, p = (v.pitch || 0) * Math.PI / 180;
    const eye = V.add(target, [dist * Math.sin(y) * Math.cos(p), dist * Math.sin(p), dist * Math.cos(y) * Math.cos(p)]);
    const own = (q) => !!tid && (q.id === tid || q.placement === tid || q.id.startsWith(tid + "/"));
    const roofed = (pt, skip) => this.geo.parts.some((q) => !q.sky && !(q.shape === "points" && (q.role === "ornament" || q.certainty === "decorative")) &&
      !skip(q) && q.instances.some((b) => b.min[1] > pt[1] && b.min[0] <= pt[0] && pt[0] <= b.max[0] && b.min[2] <= pt[2] && pt[2] <= b.max[2]));
    return (this._cuts[key] = roofed(eye, () => false) || (!!tid && roofed(target, own)));
  };
  Hologram.prototype.cameraAt = function (t, base) {
    // the base camera, then the scene's tour (flights between views), then drift and breathing
    const anim = this.geo.animation.camera, reduced = this.opt.reduced;
    let cam = Object.assign({}, base);
    // without a tour of its own, an object that opens turns to its "open" view while it opens
    let tour = anim.tour;
    if (!tour.length && (this.geo.articulations || []).length && (this.geo.presentation.views || []).some((v) => v.id === "open")) {
      const op = this.openTimes();
      tour = [{ view: "open", at: op.start, fly: Math.max(1.5, op.end - op.start) }];
    }
    if (!reduced && !this.opt.freezeCamera && this.opt.tour !== false) {
      for (let i = 0; i < tour.length; i++) {
        const s = tour[i];
        if (t < s.at) break;
        const prev = i === 0 ? base : this.cameraFor(tour[i - 1].view);
        const next = this.cameraFor(s.view), fly = s.fly || 2.2;
        const k = Math.min(1, (t - s.at) / fly), e = ease(k);
        let dy = next.yaw - prev.yaw; while (dy > 180) dy -= 360; while (dy < -180) dy += 360;
        cam = { target: V.lerp(prev.target, next.target, e), yaw: prev.yaw + dy * e,
                pitch: prev.pitch + (next.pitch - prev.pitch) * e + 8 * Math.sin(Math.PI * e),
                dist: prev.dist * Math.pow(next.dist / prev.dist, e) * (1 + 0.12 * Math.sin(Math.PI * e)),
                fov: prev.fov + (next.fov - prev.fov) * e };   // from one view's lens to the next's
      }
      const start = this.assemblyTimes().end * 0.5;
      const tt = Math.max(0, t - start);
      cam.yaw += anim.drift / 60 * tt;
      cam.dist *= 1 + anim.breathe * Math.sin(2 * Math.PI * tt / 37);
    }
    return cam;
  };
  Hologram.prototype.matrices = function (cam, aspect) {
    const y = cam.yaw * Math.PI / 180, p = cam.pitch * Math.PI / 180;
    const eye = V.add(cam.target, [cam.dist * Math.sin(y) * Math.cos(p), cam.dist * Math.sin(p), cam.dist * Math.cos(y) * Math.cos(p)]);
    const view = lookAt(eye, cam.target, Math.abs(cam.pitch) > 88 ? [0, 0, -1] : [0, 1, 0]);
    // a world's sky placements (a planet at its real angular size) lie far past the rest: the camera sees them too
    // the near plane: 1 % of the distance, or (from outside everything drawn, this.drawnBox) half the way to the
    // box's nearest point, which gives the depth buffer far finer steps across a world seen from outside (8 Dec:
    // surfaces a few millimetres apart shimmered in a world's solid view). Inside the box (a street, a room): as before.
    let near = Math.max(cam.dist * 0.01, 0.001);
    const bx = this.drawnBox;
    if (bx) {
      let d2 = 0;
      for (let a = 0; a < 3; a++) { const v = eye[a] < bx[0][a] ? bx[0][a] - eye[a] : eye[a] > bx[1][a] ? eye[a] - bx[1][a] : 0; d2 += v * v; }
      near = Math.max(near, Math.min(0.5 * Math.sqrt(d2), cam.dist * 0.5));
    }
    const far = cam.dist + Math.max(this.R * 10, this.geo.bounds.sky_far || 0);
    // the depth steps toward the eye (a detail part's bias, a fill's or an artwork's polygon offset) are steps of the
    // depth buffer: a nearer plane far out makes each one a much shorter distance, and a window flush with its wall
    // fought it at a distance (CI, 10 Dec). They are scaled by how far the near plane moved, so each is the same
    // distance in front as with 1 % of the distance, while the finer steps still separate everything else.
    this.depthStep = near / Math.max(cam.dist * 0.01, 0.001);
    // an optional screen-space offset: the object framed off-centre (room for type, a layout)
    const sh = this.opt.shift || [0, 0];
    const post = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, sh[0], sh[1], 0, 1];
    return { vp: mat4mul(post, mat4mul(perspective(cam.fov, aspect, near, far), view)), eye };
  };

  // ------------------------------------------------------------------------- drawing
  // each copy of each construct placed many times: its placement, first style and assembly span, then draw(n)
  // n records of `per` floats, each in whole texels, as a float texture 1280 texels wide (as the styles') (the copies' data and table)
  Hologram.prototype.instTex = function (data, per, n) {
    const gl = this.gl;
    const rec = Math.ceil(per / 4) * 4, h = Math.max(1, Math.ceil(n * rec / 4 / 1280)), buf = new Float32Array(1280 * h * 4);
    for (let i = 0; i < n; i++) for (let j = 0; j < per; j++) buf[i * rec + j] = data[i * per + j];
    const t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, 1280, h, 0, gl.RGBA, gl.FLOAT, buf);
    return t;
  };
  // ------------------------------------------------------------------------- a world's page draws what is on screen
  // Each placement is a piece: its runs of lines, fills, points and surfaces (contiguous, as the world compiled
  // them) and its box. A piece wholly outside the view is not drawn; asked (?lod=1), a part under a device pixel is not
  // drawn either (unseen() in the shaders). Everything stays in the page: the audit, exports and picking see it all.
  Hologram.prototype.pieceOf = function () {   // a style's placement (its index), or -1 (drawn always)
    if (this._pieceOf) return this._pieceOf;
    const g = this.geo, pix = this.placeIndex(), memo = new Int32Array(this.styles.length).fill(-2);
    return (this._pieceOf = (st) => {
      if (memo[st] !== -2) return memo[st];
      const s = this.styles[st], p = s && s[6] >= 0 ? g.parts[s[6]] : null;
      return (memo[st] = p && p.placement !== undefined && pix[p.placement] !== undefined ? pix[p.placement] : -1);
    });
  };
  Hologram.prototype.runsOf = function (pieceAt, n, base) {   // [piece, first, count] for each run of one piece
    const out = [];
    let cur = null;
    for (let i = 0; i < n; i++) {
      const k = pieceAt(base + i);
      if (cur && cur[0] === k) cur[2]++; else { cur = [k, base + i, 1]; out.push(cur); }
    }
    return out;
  };
  Hologram.prototype.pieces = function () {
    const g = this.geo, gl = this.gl;
    this.cull = null; this.lodOn = false; this.drawn = { line: 0, fill: 0, point: 0, solid: 0 };
    const W = piecesPending() ? window.HOLOGRAM_PIECES : null;   // pieces still arriving: drawn only once in
    if (!g.world || (this.opt.lod === false && !W)) return;
    const pl = this.pieceOf(), L = this.allLines, F = g.fills, P = this.allPoints, np = g.world.placements.length;
    const lo = Array.from({ length: np }, () => [Infinity, Infinity, Infinity]), hi = Array.from({ length: np }, () => [-Infinity, -Infinity, -Infinity]);
    const pix = this.placeIndex(), box = new Float32Array(Math.max(1, g.parts.length) * 8);
    g.parts.forEach((p, i) => {
      const a = [Infinity, Infinity, Infinity], b = [-Infinity, -Infinity, -Infinity];
      let size = 0;
      for (const c of p.instances || []) {
        for (let k = 0; k < 3; k++) { a[k] = Math.min(a[k], c.min[k]); b[k] = Math.max(b[k], c.max[k]); }
        size = Math.max(size, Math.hypot(c.max[0] - c.min[0], c.max[1] - c.min[1], c.max[2] - c.min[2]));
      }
      if (!(a[0] <= b[0])) { box.set([0, 0, 0, 1e9, 1e9], i * 8); return; }   // no box: always drawn
      box.set([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2, 0.5 * Math.hypot(b[0] - a[0], b[1] - a[1], b[2] - a[2]), size], i * 8);
      const k = p.placement !== undefined ? pix[p.placement] : undefined;
      if (k === undefined) return;
      // a lost part sinks out of its period by its own height: the piece reaches as far down
      for (let j = 0; j < 3; j++) { lo[k][j] = Math.min(lo[k][j], a[j] - (j === 1 ? b[1] - a[1] : 0)); hi[k][j] = Math.max(hi[k][j], b[j]); }
    });
    this.partBox = this.instTex(box, 8, Math.max(1, g.parts.length));
    // how far a line's light reaches past its box, in device pixels: its widest style's width, glow and event flare
    const reach = this.styles.reduce((m, s) => Math.max(m, 0.5 * s[2] + 1.6 * s[3]), 0) + 2.5 * 1.5 + 1.4 + 1;
    this.cull = { boxes: lo.map((a, k) => [a, hi[k]]), reach, vis: new Uint8Array(np).fill(1),
                  line: W ? W.runs.lines : this.runsOf((i) => pl(L[i * 9 + 6]), this.objectLines, 0),
                  fill: W ? W.runs.fills : this.runsOf((i) => pl(F[i * 5 + 3]), this.fillCount, 0),
                  point: W ? W.runs.points : this.runsOf((i) => pl(P[i * 7 + 4]), g.points.length / 7, 0) };
    this.lodOn = true;
  };
  // a world written as a folder (render.write_pieces): each placement's bytes in its own gzip file, fetched nearest
  // the camera first (six at a time, a browser's connections to one host) and put back where the single page holds
  // them, in the arrays and on the GPU; each placement is drawn once all its bytes are in. When every piece is in,
  // the pieces and the solid view are worked out as the single page's are: the same page from then on
  Hologram.prototype.loadPieces = function (eye, onPiece) {
    const W = window.HOLOGRAM_PIECES, gl = this.gl;
    if (!W || W.done) return Promise.resolve();
    const C = this.cull, left = new Map();
    const far = (k) => {
      if (!C || !C.boxes[k]) return Infinity;
      const [a, b] = C.boxes[k];
      let s = 0;
      for (let j = 0; j < 3; j++) { const v = Math.max(a[j] - eye[j], 0, eye[j] - b[j]); s += v * v; }
      return s >= 0 ? s : Infinity;
    };
    for (const f of W.files) left.set(f.placement, (left.get(f.placement) || 0) + 1);
    const todo = W.files.slice().sort((p, q) => far(p.placement) - far(q.placement));
    const gpu = { lines: this.lineBuf, fills: this.fillBuf, points: this.pointBuf };
    const mirror = { lines: new Uint8Array(this.allLines.buffer), points: new Uint8Array(this.allPoints.buffer) };
    const apply = (f, u8) => {
      let p = 0;
      for (const [arr, off, n] of f.runs) {
        const src = u8.subarray(p, p + n);
        p += n;
        W.bytes[arr].set(src, off);
        if (mirror[arr]) mirror[arr].set(src, off);   // the object's lines and points come first in the joined arrays
        if (gpu[arr]) { gl.bindBuffer(gl.ARRAY_BUFFER, gpu[arr]); gl.bufferSubData(gl.ARRAY_BUFFER, off, src); }
      }
      left.set(f.placement, left.get(f.placement) - 1);
      if (!left.get(f.placement)) W.loaded[f.placement] = 1;
    };
    const get = (f) => fetch(W.base + f.file).then((r) => {
      if (!r.ok) throw new Error(W.base + f.file + ": " + r.status);
      return r.arrayBuffer();
    }).then((buf) => {
      const u = new Uint8Array(buf);   // gzip, unless the host already took it off
      if (u[0] !== 0x1f || u[1] !== 0x8b) return u;
      return new Response(new Blob([u]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer().then((x) => new Uint8Array(x));
    });
    let next = 0, got = 0;
    const worker = () => {
      if (next >= todo.length) return Promise.resolve();
      const f = todo[next++];
      return get(f).then((u) => { apply(f, u); got++; if (onPiece) onPiece(got, todo.length); return worker(); });
    };
    return Promise.all(Array.from({ length: Math.min(6, todo.length) }, worker)).then(() => {
      // every byte in: the environment (a world's evidence outlines are drawn from its lines), the buffers, the
      // pieces and the solid view are made again exactly as the single page makes them at its start
      W.done = true;
      this.solidPending = null;
      for (const b of [this.lineBuf, this.fillBuf, this.pointBuf]) if (b) gl.deleteBuffer(b);
      this.buildEnvironment();
      this.upload();
    });
  };
  Hologram.prototype.cullPieces = function (vp, w, h) {   // which pieces the camera sees (any corner of its box in view)
    const C = this.cull;
    if (!C) return;
    const moved = this.arr && Object.keys(this.arr.edits || {}).length;   // arranged by hand: the boxes moved with it
    const mx = 1 + 2 * C.reach * this.dpr / w, my = 1 + 2 * C.reach * this.dpr / h;
    const W = piecesPending() ? window.HOLOGRAM_PIECES : null, all = this.opt.lod === false;
    C.boxes.forEach(([a, b], k) => {
      if (W && !W.loaded[k]) { C.vis[k] = 0; return; }   // its piece is not in yet
      if (all || moved || !(a[0] <= b[0])) { C.vis[k] = 1; return; }
      let l = 0, r = 0, d = 0, u = 0, n = 0;
      for (let i = 0; i < 8; i++) {
        const x = i & 1 ? b[0] : a[0], y = i & 2 ? b[1] : a[1], z = i & 4 ? b[2] : a[2];
        const cx = vp[0] * x + vp[4] * y + vp[8] * z + vp[12], cy = vp[1] * x + vp[5] * y + vp[9] * z + vp[13];
        const cw = vp[3] * x + vp[7] * y + vp[11] * z + vp[15];
        if (cx < -cw * mx) l++; if (cx > cw * mx) r++; if (cy < -cw * my) d++; if (cy > cw * my) u++; if (cw <= 0) n++;
      }
      C.vis[k] = (l === 8 || r === 8 || d === 8 || u === 8 || n === 8) ? 0 : 1;
    });
  };
  // the runs a kind draws now: consecutive runs on screen joined into one draw; [first, count, environment]
  Hologram.prototype.visRuns = function (runs, total) {
    const C = this.cull, out = [];
    let end = 0;
    for (const [k, s, n] of runs) {
      end = s + n;
      if (k >= 0 && !C.vis[k]) continue;
      const last = out[out.length - 1];
      if (last && last[0] + last[1] === s) last[1] += n; else out.push([s, n, false]);
    }
    if (total > end) out.push([end, total - end, true]);   // the environment after the object: always, whole
    return out;
  };
  Hologram.prototype.drawnInfo = function () { return Object.assign({}, this.drawn); };
  // the copies' textures and table for a program (data: the kind's texture)
  Hologram.prototype.useInst = function (u, data, table, copies, idx) {
    const gl = this.gl;
    gl.activeTexture(gl.TEXTURE6); gl.bindTexture(gl.TEXTURE_2D, data); gl.uniform1i(u.uInstData, 6);
    gl.activeTexture(gl.TEXTURE7); gl.bindTexture(gl.TEXTURE_2D, table); gl.uniform1i(u.uInstCopies, 7);
    if (idx && u.uInstIdx) { gl.activeTexture(gl.TEXTURE8); gl.bindTexture(gl.TEXTURE_2D, idx); gl.uniform1i(u.uInstIdx, 8); }
    gl.uniform1i(u.uCopyN, copies); gl.uniform1f(u.uInstOn, 1);
  };
  // the page's own, then every copy of every construct placed many times, in one draw
  Hologram.prototype.drawAll = function (pg, kind, total, mainVao, draw) {
    const gl = this.gl, u = pg.u, I = this.inst;
    gl.bindVertexArray(mainVao);
    if (total && this.cull && this.cull[kind]) {
      for (const [s, n, env] of this.visRuns(this.cull[kind], total)) {
        if (env && u.uLod) gl.uniform2f(u.uLod, 0, 0);   // the grid and the evidence outlines: never by size
        draw(n, s); this.drawn[kind] += n;
      }
      if (u.uLod) this.lodUniform(u);
      if (kind !== "fill") draw(0, 0, true);   // the instanced attributes back at the start
    } else if (total) { draw(total, 0); if (this.drawn) this.drawn[kind] += total; }
    if (!I || !this.instCount[kind] || !u.uInstOn) return;
    this.useInst(u, I[kind], I.table, I.copies);
    gl.bindVertexArray(kind === "line" ? I.cornerVao : kind === "point" ? I.spriteVao : I.emptyVao);
    draw(this.instCount[kind]);
    gl.uniform1f(u.uInstOn, 0);
  };
  Hologram.prototype.attribsAt = function (buf, first, stride, at) {   // the bound VAO's instanced attributes from `first`
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    for (const [loc, n, off] of at) gl.vertexAttribPointer(loc, n, gl.FLOAT, false, stride, off + first * stride);
  };
  Hologram.prototype.lodUniform = function (u) {
    const gl = this.gl;
    if (!u.uLod) return;
    // detail by size is off unless asked (?lod=1) until a measurement shows it buys frame time; then a part under
    // one device pixel is skipped
    const on = this.lodOn && this.opt.lod === true && !this.arranging() && this.lodScale;
    gl.uniform2f(u.uLod, on ? this.lodScale : 0, on ? 1 : 0);
    gl.activeTexture(gl.TEXTURE10); gl.bindTexture(gl.TEXTURE_2D, this.partBox || this.noHistTex()); gl.uniform1i(u.uPartBox, 10);
  };
  Hologram.prototype.palette = function () {
    // the compiled palette (the house one unless a person chose another), or ?palette= / ?identity=
    const hint = Object.assign({}, this.geo.presentation.style_hint || {},
                               this.opt.palette ? { palette: this.opt.palette } : {}, this.opt.identity ? { identity: this.opt.identity } : {});
    const pal = PALETTES[hint.palette] || PALETTES.violet;
    const tones = pal.tones.map(hex);
    const id = IDENTITY[hint.identity];
    if (id) tones[5] = [tones[3][0] * 0.58 + id[0] * 0.42 * 1.05, tones[3][1] * 0.58 + id[1] * 0.42 * 1.05, tones[3][2] * 0.58 + id[2] * 0.42 * 1.05];
    else tones[5] = tones[1];
    return { tones, base: hex(pal.base), haze: hex(pal.haze), haze2: hex(pal.haze2) };
  };

  // the solid view's multisampled framebuffer (colour and depth, SOLID_SAMPLES samples), the canvas's size: thin
  // parts (rails, mullions, ladders) would shimmer as they cross the pixels; drawn, it is resolved onto the canvas
  Hologram.prototype.solidTarget = function () {
    const gl = this.gl, w = gl.drawingBufferWidth, h = gl.drawingBufferHeight;
    const n = Math.min(SOLID_SAMPLES, gl.getParameter(gl.MAX_SAMPLES) || 0);
    if (n < 2) return null;
    const m = this.msaa;
    if (m && m.w === w && m.h === h) return m;
    if (m) { gl.deleteFramebuffer(m.fb); gl.deleteRenderbuffer(m.color); gl.deleteRenderbuffer(m.depth); }
    const fb = gl.createFramebuffer(), color = gl.createRenderbuffer(), depth = gl.createRenderbuffer();
    gl.bindRenderbuffer(gl.RENDERBUFFER, color);
    gl.renderbufferStorageMultisample(gl.RENDERBUFFER, n, gl.RGBA8, w, h);
    gl.bindRenderbuffer(gl.RENDERBUFFER, depth);
    gl.renderbufferStorageMultisample(gl.RENDERBUFFER, n, gl.DEPTH_COMPONENT24, w, h);
    gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, color);
    gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.RENDERBUFFER, depth);
    const ok = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.bindRenderbuffer(gl.RENDERBUFFER, null);
    this.msaa = ok ? { fb, color, depth, w, h, samples: n } : null;
    return this.msaa;
  };

  Hologram.prototype.draw = function (t, rect, viewId, opts) {
    const gl = this.gl, g = this.geo, pr = g.presentation, dpr = this.dpr;
    opts = opts || {};
    const target = (this.opt.solid && this.solid) ? this.solidTarget() : null;
    if (target) gl.bindFramebuffer(gl.FRAMEBUFFER, target.fb);
    const reducedWas = this.opt.reduced;
    if (opts.reduced !== undefined) { this.opt.reduced = opts.reduced; this.schedule = this.buildSchedule(); }
    const mode = opts.mode !== undefined ? opts.mode : this.opt.mode;
    const [x, y, w, h] = rect;
    gl.viewport(x, y, w, h);
    gl.scissor(x, y, w, h);
    gl.enable(gl.SCISSOR_TEST);
    const pal = this.palette();
    const transparent = pr.background === "transparent";
    gl.clearColor(transparent ? 0 : pal.base[0], transparent ? 0 : pal.base[1], transparent ? 0 : pal.base[2], transparent ? 0 : 1);
    gl.clearDepth(1);
    gl.depthMask(true);  // a masked depth buffer would not clear, and a sheet's next cell would inherit it
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

    this.aspect = w / h;
    const base = opts.camera || (this.userCamera && !opts.view ? this.userCamera : this.cameraFor(viewId || this.opt.view || "hero"));
    const cam = (this.userCamera && !opts.view && !opts.camera) ? base : this.cameraAt(t, base);
    this.lastCamera = cam;
    const { vp, eye } = this.matrices(cam, w / h);
    this.lastVP = vp; this.lastRect = rect;
    // a world's pieces on screen, and how many device pixels a metre makes at depth 1 (detail by size)
    this.lodScale = 0.5 * h / Math.tan(cam.fov * Math.PI / 360);
    if (this.drawn) this.drawn = { line: 0, fill: 0, point: 0, solid: 0 };
    this.cullPieces(vp, w, h);
    const s = this.state(t);
    if (typeof this.opt.buildTo === "number") s.build = this.opt.buildTo;   // a step-by-step page sets the build itself
    this.lastBuild = s.build;
    const mot = this.motionUniforms(t);
    const joints = this.jointUniforms(opts.open !== undefined ? opts.open : this.openAt(t));
    this.lastJoints = joints;
    this.uploadPose(mot, joints);

    // atmosphere
    if (!transparent && pr.atmosphere.haze > 0) {
      const core = project(vp, this.C);
      const hz = this.programs.haze;
      gl.useProgram(hz.p);
      gl.disable(gl.DEPTH_TEST); gl.disable(gl.BLEND);
      gl.uniform1f(hz.u.uTime, this.opt.reduced ? 0 : t);
      gl.uniform1f(hz.u.uAspect, w / h);
      gl.uniform1f(hz.u.uPresence, 0.55 + 0.45 * pr.atmosphere.haze);
      gl.uniform2f(hz.u.uCore, core ? core[0] * 0.5 + 0.5 : 0.5, core ? core[1] * 0.5 + 0.5 : 0.5);
      gl.uniform3fv(hz.u.uBase, pal.base); gl.uniform3fv(hz.u.uTint, V.mul(pal.haze, pr.atmosphere.haze));
      gl.uniform3fv(hz.u.uTint2, V.mul(pal.haze2, pr.atmosphere.haze));
      const sy = (s.scan[0] * (this.top - this.ground) + this.ground);
      const sc = project(vp, [this.C[0], sy, this.C[2]]);
      gl.uniform2f(hz.u.uScan, sc ? sc[1] * 0.5 + 0.5 : -1, s.scan[1] * pr.atmosphere.haze);
      gl.uniform1f(hz.u.uSeed, this.seed % 1000);
      gl.bindVertexArray(this.quadVao);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }

    const common = (pg) => {
      const u = pg.u;
      gl.useProgram(pg.p);
      gl.uniformMatrix4fv(u.uVP, false, vp);
      if (u.uEye) gl.uniform3fv(u.uEye, eye);
      if (u.uViewport) gl.uniform2f(u.uViewport, w, h);
      if (u.uDpr) gl.uniform1f(u.uDpr, dpr);
      if (u.uStyles) { gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.styleTex); gl.uniform1i(u.uStyles, 0); }
      if (u.uPalette) gl.uniform3fv(u.uPalette, pal.tones.flat());
      if (u.uCertColor) gl.uniform3fv(u.uCertColor, [].concat(...CERT_RGB));
      if (u.uMode) gl.uniform1f(u.uMode, mode === "provenance" ? 1 : 0);
      if (u.uBuild) gl.uniform1f(u.uBuild, s.build);
      if (u.uTime) gl.uniform1f(u.uTime, this.opt.reduced ? 0 : t);
      if (u.uEvent) gl.uniform4fv(u.uEvent, s.event);
      if (u.uEventP) gl.uniform4fv(u.uEventP, s.eventP);
      if (u.uBounds) gl.uniform4f(u.uBounds, this.C[0], this.C[1], this.C[2], this.R);
      if (u.uYRange) gl.uniform2f(u.uYRange, this.ground, this.top);
      if (u.uPose) { gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, this.poseTex); gl.uniform1i(u.uPose, 2); }
      if (u.uJointBase) gl.uniform1f(u.uJointBase, this.poseJointBase);
      if (u.uPlaceBase) gl.uniform1f(u.uPlaceBase, this.placeBase === undefined ? -1 : this.placeBase);
      if (u.uGhost) gl.uniform1f(u.uGhost, s.ghost);
      if (u.uStabilise) gl.uniform1f(u.uStabilise, s.stabilise);
      if (u.uGlobalAlpha) gl.uniform1f(u.uGlobalAlpha, s.globalAlpha);
      if (u.uFogDensity) gl.uniform1f(u.uFogDensity, 0.55);
      if (u.uLife) gl.uniform1f(u.uLife, s.life);
      if (u.uBase) gl.uniform3fv(u.uBase, pal.base);
      if (u.uDashScale) gl.uniform1f(u.uDashScale, 34.0);
      const hs = this.hst;   // a historical construct's state (history.js); a stock page has none
      if (u.uHist) { gl.activeTexture(gl.TEXTURE5); gl.bindTexture(gl.TEXTURE_2D, hs && hs.tex ? hs.tex : this.noHistTex()); gl.uniform1i(u.uHist, 5); }
      if (u.uHistOn) gl.uniform1f(u.uHistOn, hs && hs.tex ? 1 : 0);
      if (u.uHistT) gl.uniform1f(u.uHistT, hs ? hs.progress(t) : 1);
      if (u.uEpi) gl.uniform1f(u.uEpi, hs && hs.epi ? 1 : 0);
      if (u.uLens) gl.uniform1f(u.uLens, hs && hs.lens ? 1 : 0);
      this.lodUniform(u);
      return u;
    };

    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.enable(gl.DEPTH_TEST);
    const xray = pr.occlusion === "xray";

    const solidView = !!(this.opt.solid && this.solid);
    if (solidView) {
      const u = common(this.programs.solid), so = this.solid;
      // the world's own surfaces, then each construct placed many times, all its copies at once
      const each = (pass) => {
        const x = so.main, I = so.inst, clear = pass === "clear";
        if (x && (clear ? x.clear : x.opaque)) {
          gl.uniform1f(u.uInstOn, 0); gl.uniform3fv(u.uLo, x.lo); gl.uniform3fv(u.uSpan, x.span);
          gl.bindVertexArray(x.vao);
          if (x.runs && this.cull) for (const [s, n] of this.visRuns(x.runs[pass], 0)) {
            gl.drawElements(gl.TRIANGLES, 3 * n, x.type, 3 * s * x.size); this.drawn.solid += n;
          }
          else gl.drawElements(gl.TRIANGLES, clear ? x.clear : x.opaque, x.type, clear ? x.opaque * x.size : 0);
        }
        const L = I && (clear ? I.clear : I.opaque);
        if (L && L.n) {
          gl.activeTexture(gl.TEXTURE7); gl.bindTexture(gl.TEXTURE_2D, I.table); gl.uniform1i(u.uInstCopies, 7);
          gl.activeTexture(gl.TEXTURE9); gl.bindTexture(gl.TEXTURE_2D, I.bases); gl.uniform1i(u.uInstBases, 9);
          gl.uniform1f(u.uInstOn, 1); gl.uniform1i(u.uDrawOff, clear ? I.opaque.n : 0);
          gl.bindVertexArray(I.vao);
          if (this.md) this.md.multiDrawElementsInstancedWEBGL(gl.TRIANGLES, L.counts, 0, gl.UNSIGNED_INT, L.offsets, 0, L.copies, 0, L.n);
          else for (let d = 0; d < L.n; d++) {
            gl.uniform1i(u.uDrawId, d + (clear ? I.opaque.n : 0));
            gl.drawElementsInstanced(gl.TRIANGLES, L.counts[d], gl.UNSIGNED_INT, L.offsets[d], L.copies[d]);
          }
          gl.uniform1f(u.uInstOn, 0);
        }
      };
      gl.uniform1f(u.uFly, this.opt.fly || 0); gl.uniform2fv(u.uHi, this.opt.highlight || [0, 0]);
      // a smaller viewport has coarser subpixel snapping on large triangles (software WebGL: 4-bit subpixel);
      // scale by viewport size so every step stays under half a pixel while clearing subpixel plane tilt
      const vpBias = Math.min(12, Math.max(2, 1800 / Math.max(1, Math.min(w, h))));
      gl.uniform1f(u.uDepthUnit, this.depthUnit * (this.depthStep || 1) * vpBias);
      gl.uniform1f(u.uReveal, this.opt.reveal || 0.04); gl.uniform1f(u.uFrom, this.opt.from || 0);
      // looking at a part inside (a room, a car in a garage): the surfaces in front of it are cut away
      // (not where the view says "cutaway": false, nor in a world's view from outside: cutaway() above)
      if (u.uCut) gl.uniform1f(u.uCut, cam.cut !== false && cam.focus && cam.focus < this.R * 0.45 ? Math.max(0, cam.dist - cam.focus * 1.15) : 0);
      gl.depthFunc(gl.LEQUAL); gl.depthMask(true);
      gl.uniform1f(u.uClear, 0);
      each("opaque");
      gl.depthMask(false); gl.uniform1f(u.uClear, 1);
      each("clear");
      if (this.opt.from && so.opaque) { gl.uniform1f(u.uClear, 2); each("opaque"); }
      gl.uniform1f(u.uInstOn, 0);
    }

    // fills: glass (and dark occluders) write depth, pushed back so edges on them stay in front
    if ((this.fillCount || this.instCount.fill) && !solidView) {
      common(this.programs.fill);
      gl.depthMask(xray);
      gl.depthFunc(gl.LEQUAL);
      gl.enable(gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(1.5, 2.0 * (this.depthStep || 1));
      gl.bindVertexArray(this.fillVao);
      this.drawAll(this.programs.fill, "fill", this.fillCount, this.fillVao, (n, s) => gl.drawArrays(gl.TRIANGLES, s || 0, n));
      gl.disable(gl.POLYGON_OFFSET_FILL);
      gl.depthMask(false);
    }

    // artwork faces (supplied bytes only), then the labels' text; not while a kit's sub-assembly is shown alone
    if (this.art.length && this.opt.text !== false && !(solidView && this.opt.from)) {
      const u = common(this.programs.art);
      const certLight = { verified: 1.0, user_supplied: 0.95, traced: 0.78, inferred: 0.78, decorative: 0.6 };
      // images and text sit a hair in front of their surface (and of a clear lid over them)
      gl.enable(gl.POLYGON_OFFSET_FILL);
      gl.polygonOffset(-2.0, -4.0 * (this.depthStep || 1));
      for (const a of this.art) {
        if (!a.ready) continue;
        gl.uniform1f(u.uSlot, a.slot);
        gl.uniform1f(u.uJointArt, a.joint);
        gl.uniform1f(u.uPartArt, g.parts.findIndex((p) => p.id === a.part));
        if (u.uPlaceArt) { const k = this.placeIndex()[String(a.part || "").split("/")[0]]; gl.uniform1f(u.uPlaceArt, k === undefined ? -1 : k); }
        gl.uniform1f(u.uPhaseArt, a.phase);
        gl.uniform2f(u.uMask, a.mask[0], a.mask[1]);
        const k = certLight[a.certainty] || 0.8, tint = mode === "provenance" ? CERT_RGB[CERT_CODE[a.certainty]] || pal.tones[1] : pal.tones[1];
        gl.uniform4f(u.uText, tint[0] * k, tint[1] * k, tint[2] * k, a.text ? 1 : 0);
        gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, a.tex); gl.uniform1i(u.uTex, 1);
        gl.depthFunc(gl.LEQUAL);
        gl.bindVertexArray(a.vao);
        gl.drawArrays(gl.TRIANGLES, 0, 6);
      }
      gl.disable(gl.POLYGON_OFFSET_FILL);
    }

    // lines: the under-stroke ink, then light — in front of the glass, then (xray) faintly behind it
    const lu = common(this.programs.line);
    gl.bindVertexArray(this.lineVao);
    const total = this.allLines.length / 9;
    const passes = solidView ? [] : xray ? [[gl.LEQUAL, 1.0], [gl.GREATER, 0.24]] : [[gl.ALWAYS, 1.0]];
    for (const [fn, hidden] of passes) {
      gl.depthFunc(fn);
      gl.uniform1f(lu.uHidden, hidden);
      for (const ink of [1, 0]) {   // the under-stroke of every line, then the light of every line
        gl.uniform1f(lu.uInk, ink);
        this.drawAll(this.programs.line, "line", total, this.lineVao, (n, s, reset) => {
          if (s || reset) this.attribsAt(this.lineBuf, s, 36, [[1, 3, 0], [2, 3, 12], [3, 1, 24], [4, 2, 28]]);
          if (n) gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, n);
          if (s && !reset) this.attribsAt(this.lineBuf, 0, 36, [[1, 3, 0], [2, 3, 12], [3, 1, 24], [4, 2, 28]]);
        });
      }
    }

    // sprites
    if ((this.pointCount || this.instCount.point) && pr.atmosphere.motes > 0 && !solidView) {
      common(this.programs.point);
      gl.depthFunc(xray ? gl.LEQUAL : gl.ALWAYS);
      gl.bindVertexArray(this.pointVao);
      this.drawAll(this.programs.point, "point", this.pointCount, this.pointVao, (n, s, reset) => {
        const at = [[1, 3, 0], [2, 1, 12], [3, 1, 16], [4, 1, 20], [5, 1, 24]];
        if (s || reset) this.attribsAt(this.pointBuf, s, 28, at);
        if (n) gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, n);
        if (s && !reset) this.attribsAt(this.pointBuf, 0, 28, at);
      });
    }

    // dressing: scanlines and vignette over this viewport
    gl.disable(gl.DEPTH_TEST);
    if (!transparent) {
      const dr = this.programs.dress;
      gl.useProgram(dr.p);
      gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      gl.uniform2f(dr.u.uSize, w, h);
      gl.uniform1f(dr.u.uDpr, dpr);
      gl.uniform1f(dr.u.uScanlines, pr.atmosphere.scanlines && !solidView ? 1 : 0);
      gl.uniform1f(dr.u.uVignette, pr.atmosphere.vignette ? 1 : 0);
      gl.uniform1f(dr.u.uVeil, 0);
      gl.bindVertexArray(this.quadVao);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
    gl.bindVertexArray(null);
    if (target) {   // resolved onto the canvas, this viewport only (the scissor holds it)
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, target.fb);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);
      gl.blitFramebuffer(x, y, x + w, y + h, x, y, x + w, y + h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    }
    gl.disable(gl.SCISSOR_TEST);
    if (opts.reduced !== undefined) { this.opt.reduced = reducedWas; this.schedule = this.buildSchedule(); }
    return { vp, rect, state: s };
  };

  // ------------------------------------------------------------------------- page
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }

  function boot() {
    const geo = window.HOLOGRAM_GEOMETRY;
    const q = new URLSearchParams(location.search);
    const prefersReduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const opt = {
      t: q.has("t") ? parseFloat(q.get("t")) : null,
      view: q.get("view") || "hero",
      reduced: q.get("motion") === "reduced" || (prefersReduced && q.get("motion") !== "full"),
      mode: q.get("mode") === "provenance" ? "provenance" : "light",
      solid: q.get("mode") === "solid" || q.get("solid") === "1",
      ui: q.get("ui") !== "0", labels: q.get("labels") === "1", caption: q.get("caption") !== "0", text: q.get("text") !== "0",
      sheet: q.get("sheet"), fps: q.has("fps") ? parseInt(q.get("fps"), 10) : 30, capture: q.get("capture") === "1",
      open: q.has("open") ? Math.max(0, Math.min(1, parseFloat(q.get("open")) || 0)) : null,
      shift: q.has("shift") ? q.get("shift").split(",").map((x) => Math.max(-0.9, Math.min(0.9, parseFloat(x) || 0))).concat([0]).slice(0, 2) : null,
      zoom: q.has("zoom") ? Math.max(0.3, Math.min(4, parseFloat(q.get("zoom")) || 1)) : 1,
      palette: q.get("palette"), identity: q.get("identity"),
      // a world's page: lod=0 draws every piece and part, always; lod=1 also skips the parts under a device pixel
      lod: q.get("lod") === "0" ? false : q.get("lod") === "1" ? true : undefined,
      // camera=still: the view's own fitted framing, no tour, drift or breathing (the review's hero)
      freezeCamera: q.get("camera") === "still",
      // a page shown inside an app (Hermes) keeps the camera where the person leaves it: no tour, no drift
      tour: q.get("tour") === "1" ? true : q.get("tour") === "0" ? false : (() => { try { return window.self === window.top; } catch (e) { return false; } })(),
      idleReturn: q.get("return") === "1",
    };
    const stage = document.getElementById("stage");
    const canvas = document.getElementById("holo");
    const overlay = document.getElementById("overlay");
    let holo;
    try { holo = new Hologram(canvas, geo, opt); }
    catch (err) { document.body.setAttribute("data-error", String(err.message || err)); overlay.appendChild(el("pre", "error", String(err.message || err))); window.HOLO = { ready: Promise.reject(err) }; return; }
    holo.dpr = Math.min(2, window.devicePixelRatio || 1);
    const resize = () => {
      const r = stage.getBoundingClientRect();
      canvas.width = Math.max(1, Math.round(r.width * holo.dpr)); canvas.height = Math.max(1, Math.round(r.height * holo.dpr));
    };
    resize();

    // the datasets a caption names: a world gathers many (each construct's), so two at most and a count of the rest
    const dataLines = (list) => {
      const cap = geo.world ? 2 : 6;
      list.slice(0, cap).forEach((s) => caption.appendChild(el("div", "meta", "DATA: " + s.title)));
      if (list.length > cap) caption.appendChild(el("div", "meta", "+" + (list.length - cap) + " MORE DATASETS (P SHOWS EACH PART'S)"));
    };
    // caption: what this is and how much of it is evidence (never implies exact accuracy)
    const subj = geo.subject;
    const accuracy = { generic: "GENERIC RECONSTRUCTION", approximate: "APPROXIMATE RECONSTRUCTION", documented: "DOCUMENTED RECONSTRUCTION",
      original: "ORIGINAL DESIGN", recorded: "RECORDED RUN" }[subj.accuracy];
    const worldNote = geo.world ? (geo.world.placements.length === 1 ? "1 CONSTRUCT" : geo.world.placements.length + " CONSTRUCTS, EACH ITS OWN") : null;
    const caption = el("div", "caption");
    caption.appendChild(el("div", "title", geo.title));
    caption.appendChild(el("div", "meta", [geo.world ? worldNote : accuracy, subj.synthetic ? "SYNTHETIC EXAMPLE" : null, geo.counts.lines + " LINES"].filter(Boolean).join(", ")));
    if ((geo.provenance.assets || []).some((a) => a.provenance === "generated-decorative")) caption.appendChild(el("div", "meta warn", "ARTWORK: GENERATED DECORATION, NOT AUTHENTIC"));
    // terrain says how its relief is known, at what scale, and whose data it is
    const relief = geo.parts.find((p) => p.shape === "terrain");
    if (relief) {
      const measured = relief.certainty === "verified" || relief.certainty === "user_supplied";
      const fact = (k) => ((geo.provenance.facts || []).find((f) => f.key === k) || {}).value;
      const ex = fact("terrain.vertical_exaggeration");
      caption.appendChild(el("div", "meta", [measured ? "MEASURED TERRAIN" : "SKETCHED TERRAIN", fact("terrain.scale"),
        ex && ex !== 1 ? "HEIGHTS ×" + ex : null].filter(Boolean).join(", ")));
      dataLines((geo.provenance.sources || []).filter((s) => s.kind === "dataset"));
    }
    // a globe says the same of its coastlines
    const coast = !relief && geo.parts.find((p) => p.shape === "globe" && p.role === "identity");
    if (coast) {
      const measured = coast.certainty === "verified" || coast.certainty === "user_supplied";
      const scale = ((geo.provenance.facts || []).find((f) => f.key === "globe.scale") || {}).value;
      caption.appendChild(el("div", "meta", [measured ? "MEASURED COASTLINES" : "SKETCHED COASTLINES", scale].filter(Boolean).join(", ")));
      dataLines((geo.provenance.sources || []).filter((s) => s.kind === "dataset"));
    }
    // a note on how this construct records its evidence (an older construct, say), in the provenance view only
    const provNote = ((geo.provenance || {}).authoring || {}).provenance_note;
    if (provNote) caption.appendChild(el("div", "provnote", provNote));
    if (!opt.caption || opt.sheet) caption.style.display = "none";
    overlay.appendChild(caption);
    // provenance legend: each kind of evidence the construct has, how many parts, and what the verified ones cite
    const legend = el("div", "legend");
    const sourceOf = {}, factOf = {};
    (geo.provenance.sources || []).forEach((s) => { sourceOf[s.id] = s; });
    (geo.provenance.facts || []).forEach((f) => { factOf[f.key] = f; });
    const cited = (p, axis) => {   // the sources behind a verified axis: a size its verified facts' sources, a shape its own
      const facts = axis === "size" ? (p.basis || []).map((k) => factOf[k]).filter((f) => f && f.certainty === "verified" && f.source) : [];
      return facts.length ? facts.map((f) => f.source) : p.source ? [p.source] : [];
    };
    const kinds = [["verified", "VERIFIED", ["size", "shape"]], ["size_verified", "SIZE VERIFIED", ["size"]],
      ["shape_verified", "SHAPE VERIFIED", ["shape"]], ["traced", "TRACED", null], ["user_supplied", "USER-SUPPLIED", null],
      ["analogy", "BY ANALOGY", null], ["inferred", "INFERRED", null], ["decorative", "DECORATIVE", null]];
    kinds.forEach(([k, label, axes]) => {
      const parts = geo.parts.filter((p) => provClass(p) === k);
      if (!parts.length) return;
      const row = el("div", "row " + k), sw = el("span", "swatch"), text = el("span", "", label + " (" + parts.length + ")");
      row.appendChild(sw); row.appendChild(text);
      legend.appendChild(row);
      // the shades: deepest first, each with its count; one shade alone is said on the row itself
      const shades = SHADES[k] ? SHADES[k].map((_, i) => SHADES[k].length - i).filter((l) => parts.some((p) => p.evidence === l)) : [];
      const shade = (l) => rgbCss(CERT_RGB[CERT_CODE[k + "-" + l]]);
      const checkedBy = (l) => {   // the comparisons that passed, for the deepest shade
        if (l !== SHADES[k].length) return;
        const refs = new Set(parts.filter((p) => p.evidence === l).map((p) => p.source));
        (geo.provenance.checked || []).filter((c) => refs.has(c.reference) && sourceOf[c.reference]).forEach((c) => {
          const src = el("div", "src", sourceOf[c.reference].title + ", " + Math.round(c.iou * 100) + "% overlap");
          src.title = sourceOf[c.reference].title;
          legend.appendChild(src);
        });
      };
      // designed parts made to a requirement (the user's, or the documentation's) apart from those designed freely,
      // with the sources of those requirements
      const wanted = (p) => (p.basis || []).filter((b) => factOf[b] && factOf[b].requirement);
      const toReq = k === "inferred" ? parts.filter((p) => p.evidence === 1 && wanted(p).length) : [];
      const designed = (l) => {
        if (l !== 1 || !toReq.length) return;
        [["DESIGNED TO A REQUIREMENT", toReq.length], ["DESIGNED", parts.filter((p) => p.evidence === 1).length - toReq.length]]
          .forEach(([name, n]) => {
            if (!n) return;
            const sub = el("div", "row sub"), s2 = el("span", "swatch");
            s2.style.background = shade(1);
            sub.appendChild(s2); sub.appendChild(el("span", "", name + " (" + n + ")"));
            legend.appendChild(sub);
            if (name !== "DESIGNED") {
              const ids = [...new Set(toReq.flatMap((p) => wanted(p).map((b) => factOf[b].source)))].filter((id) => sourceOf[id]);
              ids.slice(0, 3).forEach((id) => {
                const src = el("div", "src", sourceOf[id].title);
                src.title = sourceOf[id].title;
                legend.appendChild(src);
              });
              if (ids.length > 3) legend.appendChild(el("div", "src more", "+" + (ids.length - 3) + " MORE"));
            }
          });
      };
      if (shades.length === 1) {
        sw.style.background = shade(shades[0]);
        text.textContent = label + ", " + SHADES[k][shades[0] - 1] + " (" + parts.length + ")";
        checkedBy(shades[0]);
        designed(shades[0]);
      } else if (shades.length > 1) {
        sw.style.background = "linear-gradient(90deg," + shades.slice().reverse().map(shade).join(",") + ")";
        shades.forEach((l) => {
          const sub = el("div", "row sub"), s2 = el("span", "swatch");
          s2.style.background = shade(l);
          sub.appendChild(s2); sub.appendChild(el("span", "", SHADES[k][l - 1] + " (" + parts.filter((p) => p.evidence === l).length + ")"));
          if (l === 1 && toReq.length) return designed(l);   // said as its two kinds instead
          legend.appendChild(sub);
          checkedBy(l);
        });
      }
      if (!axes) return;
      const ids = [...new Set(parts.flatMap((p) => axes.flatMap((ax) => cited(p, ax))))].filter((id) => sourceOf[id]);
      ids.slice(0, 3).forEach((id) => {
        const src = el("div", "src", sourceOf[id].title);
        src.title = sourceOf[id].title;
        legend.appendChild(src);
      });
      if (ids.length > 3) legend.appendChild(el("div", "src more", "+" + (ids.length - 3) + " MORE"));
    });
    // a design built from real things: how many parts rest on a measured fact, a sourced principle, their own decision
    const restsOn = [["measured", "MEASURED FROM A SOURCE"], ["principle", "ON A SOURCED PRINCIPLE"], ["decision", "A DESIGN DECISION"]]
      .map(([k, name]) => [name, geo.parts.filter((p) => (p.rests_on || []).some((b) => b.kind === k)).length]).filter(([, n]) => n);
    if (restsOn.length) {
      legend.appendChild(el("div", "row", "DESIGNED FROM"));
      restsOn.forEach(([name, n]) => legend.appendChild(el("div", "src", name + " (" + n + ")")));
    }
    overlay.appendChild(legend);
    const help = el("div", "help", "drag to orbit, wheel to zoom, arrows to fly, space and shift up and down, double-click to focus, F skip, P provenance" +
      (holo.solid || holo.solidPending ? ", S solid" : "") + (geo.world ? ", A arrange" : "") + ", ? every key");
    overlay.appendChild(help);
    // a world: its views by name (the whole, each placement, the world's own), each a click away
    const viewsBar = el("div", "viewsbar");
    if (geo.world && (geo.presentation.views || []).length) {
      viewsBar.setAttribute("role", "toolbar");
      viewsBar.setAttribute("aria-label", "Views of " + geo.title);
      const pick = (id, b) => {
        toView(id);
        [...viewsBar.children].forEach((x) => { if (!x.classList.contains("fold")) x.setAttribute("aria-pressed", String(x === b)); });
        kick();
      };
      // the world's own views first; one per placement after them, folded behind one button when there are many
      const placed = new Set(geo.world.placements.map((r) => r.id));
      const own = geo.presentation.views.filter((v) => !placed.has(v.id)), each = geo.presentation.views.filter((v) => placed.has(v.id));
      const add = (v, cls) => {
        const b = el("button", cls || "", String(v.label || v.id).toUpperCase());
        b.type = "button"; b.setAttribute("aria-pressed", String(v.id === opt.view));
        b.addEventListener("click", () => pick(v.id, b));
        viewsBar.appendChild(b);
        return b;
      };
      add({ id: "hero", label: "Whole" });
      if (own.length > 6) {
        const shown = own.slice(0, 5), rest = own.slice(5);
        shown.forEach((v) => add(v));
        const activeRest = rest.find((v) => v.id === opt.view);
        if (activeRest) add(activeRest);
        const hiddenOwn = rest.filter((v) => v !== activeRest);
        const vt = el("button", "fold", "VIEWS (" + hiddenOwn.length + ") ▾");
        vt.type = "button"; vt.setAttribute("aria-expanded", "false");
        const items = hiddenOwn.map((v) => { const b = add(v, "own"); b.hidden = true; return b; });
        vt.addEventListener("click", () => {
          const open = vt.getAttribute("aria-expanded") !== "true";
          vt.setAttribute("aria-expanded", String(open)); vt.textContent = "VIEWS (" + hiddenOwn.length + ") " + (open ? "▴" : "▾");
          items.forEach((b) => { b.hidden = !open; });
        });
        viewsBar.insertBefore(vt, items[0]);
      } else own.forEach((v) => add(v));
      if (each.length > 4) {
        const t = el("button", "fold", "CONSTRUCTS (" + each.length + ") ▾");
        t.type = "button"; t.setAttribute("aria-expanded", "false");
        const items = each.map((v) => { const b = add(v, "each"); b.hidden = true; return b; });
        t.addEventListener("click", () => {
          const open = t.getAttribute("aria-expanded") !== "true";
          t.setAttribute("aria-expanded", String(open)); t.textContent = "CONSTRUCTS (" + each.length + ") " + (open ? "▴" : "▾");
          items.forEach((b) => { b.hidden = !open; });
        });
        viewsBar.insertBefore(t, items[0]);
      } else each.forEach((v) => add(v));
      overlay.appendChild(viewsBar);
    }
    const labels = el("div", "labels"); overlay.appendChild(labels);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg"); svg.setAttribute("class", "leaders"); overlay.appendChild(svg);
    const sheetCaps = el("div", "sheetcaps"); overlay.appendChild(sheetCaps);
    const setUi = () => {
      document.body.classList.toggle("noui", !opt.ui);
      // the legend says what the colours mean, so it shows wherever P does (an embedded page too); not in a still
      legend.style.display = opt.mode === "provenance" && (opt.ui || !opt.capture) ? "block" : "none";
      document.body.classList.toggle("provenance", opt.mode === "provenance");
      document.body.classList.toggle("solid", !!(opt.solid && holo.solid));
      help.style.display = opt.ui && !opt.capture ? "block" : "none";
      viewsBar.style.display = opt.ui && !opt.capture ? "flex" : "none";
    };
    setUi();

    let clock0 = performance.now(), paused = false, pausedAt = 0, frozen = opt.t;
    const now = () => frozen !== null ? frozen : paused ? pausedAt : (performance.now() - clock0) / 1000;

    function placeLabels(vp, rect, t) {
      labels.textContent = ""; svg.textContent = "";
      if (!opt.labels || opt.sheet) return;
      // a label waits for its part: shown once the build has reached the point it names, never over an empty frame
      const at = holo.assemblyTimes(), st = holo.state(t), begun = t >= at.ghost + at.collapse;
      const cw = canvas.width / holo.dpr, ch = canvas.height / holo.dpr;
      svg.setAttribute("viewBox", "0 0 " + cw + " " + ch);
      const placed = [];
      const free = (x, y, w) => !placed.some((r) => x < r[0] + r[2] + 8 && x + w + 8 > r[0] && Math.abs(y - r[1]) < 22);
      (geo.annotations || []).forEach((a, i) => {
        const shown = !begun ? 0 : a.phase === undefined ? 1 : Math.max(0, Math.min(1, (st.build - a.phase) / 0.03));
        if (shown <= 0) return;
        let anchor = a.anchor;
        if (a.joint >= 0 && holo.lastJoints) {  // follow the part as it opens
          const m = holo.lastJoints.subarray(a.joint * 16, a.joint * 16 + 16), q = anchor;
          anchor = [0, 1, 2].map((r) => m[r] * q[0] + m[4 + r] * q[1] + m[8 + r] * q[2] + m[12 + r]);
        }
        const p = project(vp, anchor);
        if (!p || p[2] <= 0) return;
        const sx = (p[0] * 0.5 + 0.5) * cw, sy = (1 - (p[1] * 0.5 + 0.5)) * ch;
        // to the side away from the object's centre, lifted, then nudged until it overlaps no other label
        const c = project(vp, holo.C), right = !c || sx >= (c[0] * 0.5 + 0.5) * cw;
        const w = 9 + 6.6 * a.text.length;
        let lx = sx + (right ? 70 : -70), ly = sy - 40;
        for (let k = 0; k < 12 && !free(right ? lx : lx - w, ly, w); k++) ly -= 24;
        placed.push([right ? lx : lx - w, ly, w]);
        const line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
        line.setAttribute("points", sx + "," + sy + " " + lx + "," + ly);
        line.style.opacity = shown;
        svg.appendChild(line);
        const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        dot.setAttribute("cx", sx); dot.setAttribute("cy", sy); dot.setAttribute("r", 2.2); dot.style.opacity = shown;
        svg.appendChild(dot);
        const tag = el("div", "label " + a.certainty, a.text);
        tag.style.left = lx + "px"; tag.style.top = ly + "px"; tag.style.opacity = shown;
        if (!right) tag.classList.add("left");
        labels.appendChild(tag);
      });
    }

    function sheetCells(kind) {
      const at = holo.assemblyTimes(), first = holo.schedule[0];
      const end = at.end;
      if (kind === "views") return ["hero", "front", "side", "back", "top", "three-quarter"].map((v) => ({ label: v.toUpperCase(), t: end + 0.01, view: v, reduced: true }));
      if (kind === "assembly") {
        // the opening preview (a ceremony's faint ghost of the whole, before it collapses) is one labelled cell; the
        // samples start with the build, so a whole object first and a body later never reads as parts disappearing
        const start = at.ghost + at.collapse;
        const ts = end > 0 ? [0.1, 0.25, 0.45, 0.65, 0.85].map((k) => start + k * at.build).concat([start + at.build + 0.2, end + 0.3]) : [0];
        const cells = ts.map((t) => ({ label: "T " + t.toFixed(2) + " S", t, view: "hero", freezeCamera: true }));
        return at.ghost ? [{ label: "PREVIEW BEFORE THE BUILD, T " + (0.4 * at.ghost).toFixed(2) + " S", t: 0.4 * at.ghost, view: "hero", freezeCamera: true }].concat(cells) : cells;
      }
      if (kind === "life") {
        const evs = holo.schedule.slice(0, 6);
        return evs.length ? evs.map((e) => ({ label: e.kind.toUpperCase() + " " + (e.t0 + e.dur * 0.45).toFixed(1) + " S", t: e.t0 + e.dur * 0.45, view: "hero", freezeCamera: true }))
                          : [{ label: "LIFE OFF", t: end + 1, view: "hero" }];
      }
      if (kind === "motion") { const op = holo.openTimes(), span = Math.max(7.5, op.end - end + 1.5);
        return [0, 0.2, 0.4, 0.6, 0.8, 1].map((k) => ({ label: "MOTION " + (end + k * span).toFixed(1) + " S", t: end + k * span, view: "hero" })); }
      if (kind === "provenance") return ["hero", "front", "side"].map((v) => ({ label: "PROVENANCE " + v.toUpperCase(), t: end + 0.01, view: v, reduced: true, mode: "provenance" }));
      // the surfaces from every side, as a modelling program shows them: what the light forgives shows here
      if (kind === "solid") return holo.solid ? ["front", "side", "back", "top"].map((v) => ({ label: "SOLID " + v.toUpperCase(), t: end + 0.01, view: v, reduced: true, solid: true })) : [];
      if (kind === "tour") return (geo.animation.camera.tour || []).map((s) => ({ label: "TOUR " + s.view.toUpperCase() + " " + (s.at + (s.fly || 2.2)).toFixed(1) + " S", t: s.at + (s.fly || 2.2) + 0.05, view: "hero" }));
      return [];
    }

    function renderSheet(kind) {
      const cells = kind === "all" ? [].concat(sheetCells("assembly").slice(0, 4), sheetCells("views").slice(0, 4), sheetCells("life").slice(0, 2), sheetCells("provenance").slice(0, 2)) : sheetCells(kind);
      const n = cells.length, cols = n <= 4 ? 2 : 3, rows = Math.ceil(n / cols);
      const W = canvas.width, H = canvas.height, cw = Math.floor(W / cols), chh = Math.floor(H / rows);
      sheetCaps.textContent = "";
      const held = holo.opt.freezeCamera, heldSolid = holo.opt.solid;
      cells.forEach((c, i) => {
        const col = i % cols, row = Math.floor(i / cols);
        holo.opt.freezeCamera = !!c.freezeCamera;
        holo.opt.solid = c.solid ? true : heldSolid;
        holo.draw(c.t, [col * cw + 1, H - (row + 1) * chh + 1, cw - 2, chh - 2], c.view, { view: c.view, reduced: c.reduced, mode: c.mode });
        const cap = el("div", "cell", c.label);
        cap.style.left = (col * cw / holo.dpr + 10) + "px"; cap.style.top = (row * chh / holo.dpr + 8) + "px";
        sheetCaps.appendChild(cap);
      });
      holo.opt.freezeCamera = held; holo.opt.solid = heldSolid;
      const head = el("div", "sheethead", geo.title + " — " + kind.toUpperCase() + ", " + accuracy + (subj.synthetic ? ", SYNTHETIC" : ""));
      sheetCaps.appendChild(head);
    }

    function frame() {
      const t = now();
      if (opt.sheet) { renderSheet(opt.sheet); return; }
      const out = holo.draw(t, [0, 0, canvas.width, canvas.height], opt.view, {});
      placeLabels(out.vp, out.rect, t);
    }

    // a world arranged by hand (A): click a construct to choose it (again on the same spot: the one behind it), drag
    // to move it over the ground, Shift-drag or Q/E to turn it, arrows to nudge, PgUp/PgDn to lift, Esc to let go
    const arrangeBox = el("div", "arrange");
    const arrangeOn = () => holo.arranging();
    holo.arr = { on: false, sel: null, edits: {}, multi: new Set(), snap: false, past: [], future: [], hits: [] };
    // every change while arranging can be stepped back (⌘Z) and forward (⇧⌘Z) until it is saved
    const remember = () => { holo.arr.past.push(JSON.stringify(holo.arr.edits)); if (holo.arr.past.length > 200) holo.arr.past.shift(); holo.arr.future = []; };
    const stepBack = (back) => {
      const from = back ? holo.arr.past : holo.arr.future, to = back ? holo.arr.future : holo.arr.past;
      if (!from.length) return false;
      to.push(JSON.stringify(holo.arr.edits)); holo.arr.edits = JSON.parse(from.pop());
      arrangeTell(); kick(); return true;
    };
    let hitsAt = 0;
    const checkHits = (force) => {   // the collision preview, at most every 120 ms while dragging
      const sel = holo.arr.sel;
      if (!sel) { holo.arr.hits = []; return; }
      if (!force && performance.now() - hitsAt < 120) return;
      hitsAt = performance.now();
      const skip = new Set([...holo.arr.multi].concat(geo.world.placements.filter((q) => holo.carriedBy(q.id, sel)).map((q) => q.id)));
      holo.arr.hits = holo.runsInto(sel, skip);
    };
    let lastPick = null;
    const arrangeTell = () => {
      const ch = holo.arrangeChanges(), sel = holo.arr.sel, e = sel && holo.arr.edits[sel];
      const r = sel && geo.world.placements.find((q) => q.id === sel);
      arrangeBox.textContent = "";
      arrangeBox.appendChild(el("div", "head", "ARRANGING" + (ch.length ? ", " + ch.length + " CHANGED" : "") +
        (holo.arr.multi.size > 1 ? ", " + holo.arr.multi.size + " CHOSEN" : "") + (holo.arr.snap ? ", SNAP ON" : "")));
      arrangeBox.appendChild(el("div", "sel", r ? String(r.label || r.title || sel).toUpperCase() +
        (e ? ", MOVED " + Math.hypot(e.move[0], e.move[2]).toFixed(2) + " M" + (Math.abs(e.move[1]) > 5e-4 ? ", LIFTED " + e.move[1].toFixed(2) + " M" : "") +
             ", TURNED " + Math.round(e.turn) + "°" : "") : "CLICK A CONSTRUCT TO CHOOSE IT"));
      if (holo.arr.hits.length) arrangeBox.appendChild(el("div", "warn", "RUNS INTO " + holo.arr.hits.join(", ").toUpperCase()));
      arrangeBox.appendChild(el("div", "keys", "DRAG: IT RIDES ON WHAT IS UNDER THE POINTER (ALT KEEPS ITS LEVEL), ⌘-CLICK CHOOSES MORE, SHIFT-DRAG OR Q E TURN, ARROWS NUDGE, PGUP PGDN LIFT, N SNAP, ⌘Z UNDO, ⌫ PUT BACK, ESC LET GO, A DONE"));
      arrangeBox.style.display = arrangeOn() && opt.ui ? "block" : "none";
      if (typeof window.HOLO === "object" && window.HOLO && typeof window.HOLO.onArrange === "function") {
        try { window.HOLO.onArrange({ on: arrangeOn(), selected: sel || null, changes: ch, hits: holo.arr.hits.slice(), several: holo.arr.multi.size,
                                       snap: holo.arr.snap, canUndo: holo.arr.past.length > 0, canRedo: holo.arr.future.length > 0 }); } catch (err) { /* the listener's own problem */ }
      }
    };
    const setArrange = (on) => {
      if (!geo.world) return;
      holo.arr.on = !!on;
      if (!on) { holo.arr.sel = null; holo.arr.multi.clear(); holo.arr.hits = []; }
      if (on && !holo.userCamera) holo.userCamera = holo.cameraAt(now(), holo.cameraFor(opt.view));
      document.body.classList.toggle("arranging", !!on);
      arrangeTell(); kick();
    };
    const editOf = (id) => holo.arr.edits[id] || (holo.arr.edits[id] = { move: [0, 0, 0], turn: 0, pivot: holo.pivotOf(id) });
    // a world-space step turned into the frame the placement stood in (its host may have been turned)
    const local = (id, w) => {
      const r = geo.world.placements.find((q) => q.id === id), host = r && r.on ? String(r.on).split("/")[0] : null;
      if (!host) return w;
      const R = holo.placeMotion(host).R;
      return [R[0][0] * w[0] + R[1][0] * w[1] + R[2][0] * w[2], R[0][1] * w[0] + R[1][1] * w[1] + R[2][1] * w[2], R[0][2] * w[0] + R[1][2] * w[1] + R[2][2] * w[2]];
    };
    const groundAt = (px, py, y) => {   // where the pointer meets the level y
      const r = canvas.getBoundingClientRect(), inv = holo.lastVP && mat4inv(holo.lastVP);
      if (!inv) return null;
      const nx = px / r.width * 2 - 1, ny = 1 - py / r.height * 2;
      const un = (z) => { const o = [0, 0, 0, 0]; for (let i = 0; i < 4; i++) o[i] = inv[i] * nx + inv[4 + i] * ny + inv[8 + i] * z + inv[12 + i]; return [o[0] / o[3], o[1] / o[3], o[2] / o[3]]; };
      const a = un(-1), b = un(1), dy = b[1] - a[1];
      if (Math.abs(dy) < 1e-9) return null;
      const t = (y - a[1]) / dy;
      return t > 0 ? [a[0] + (b[0] - a[0]) * t, y, a[2] + (b[2] - a[2]) * t] : null;
    };

    // Finish (the card's): click a part in the solid view to choose its colour and finish; the card saves it
    holo.fin = { on: false };
    const globRe = (pat) => new RegExp("^" + String(pat).replace(/[.+^${}()|\\]/g, "\\$&").replace(/\*/g, ".*").replace(/\?/g, ".") + "$");
    const localId = (p) => (p.placement !== undefined && p.placement !== null && p.id.startsWith(p.placement + "/") ? p.id.slice(p.placement.length + 1) : p.id);
    const setFinish = (on) => {
      holo.fin.on = !!on;
      if (on && holo.arr && holo.arr.on) setArrange(false);
      if (on && holo.solid && !opt.solid) { opt.solid = true; holo.opt.solid = true; setUi(); }
      if (!on) holo.previewColours(null);
      document.body.classList.toggle("finishing", !!on); kick();
    };
    // only what has surfaces takes a colour (a seam or an edge line has none): the parts the solid view draws
    let surfaced = null;
    const hasSurface = (pi) => {
      if (!surfaced || piecesPending()) {   // pieces still arriving: not kept until all are in
        surfaced = new Set();
        const sd = window.HOLOGRAM_SOLID;
        if (sd && sd.sty) {
          const t = typeof sd.sty === "string" ? atob(sd.sty) : null, u = t ? new Uint16Array(t.length >> 1) : new Uint16Array(sd.sty.buffer);
          if (t) for (let i = 0; i < u.length; i++) u[i] = t.charCodeAt(2 * i) | (t.charCodeAt(2 * i + 1) << 8);
          for (const si of new Set(u)) { const st = holo.styles[si]; if (st && st[6] >= 0) surfaced.add(st[6]); }
        }
      }
      return surfaced.size ? surfaced.has(pi) : true;
    };
    // the exact part under the pointer: the solid view's own triangles, nearest first (a box test would give a car's
    // body for a click on its wheel); decoded once, on the first click
    let mesh = null;
    const triPick = (px, py, w, h) => {
      const sd = window.HOLOGRAM_SOLID, ray = holo.rayAt(px, py, w, h);
      if (!sd || !sd.vertices || !ray || !holo.solid) return null;
      if (!mesh) {
        const raw = (b64) => { if (typeof b64 !== "string") return b64.buffer; const t = atob(b64), u = new Uint8Array(t.length); for (let i = 0; i < t.length; i++) u[i] = t.charCodeAt(i); return u.buffer; };
        const q = new Uint16Array(raw(sd.pos)), lo = holo.solid.lo, sp = holo.solid.span, P = new Float32Array(q.length);
        for (let i = 0; i < q.length; i++) P[i] = lo[i % 3] + q[i] / 65535 * sp[i % 3];
        mesh = { P, I: sd.wide ? new Uint32Array(raw(sd.idx)) : new Uint16Array(raw(sd.idx)), S: new Uint16Array(raw(sd.sty)) };
      }
      const { P, I, S } = mesh, o = ray.o, d = ray.d;
      let best = Infinity, bi = -1;
      for (let k = 0; k + 2 < I.length; k += 3) {
        const st = holo.styles[S[I[k]]], pi = st ? st[6] : -1;
        if (pi >= 0 && holo.periodPickable && !holo.periodPickable(geo.parts[pi])) continue;
        const a = I[k] * 3, b = I[k + 1] * 3, c = I[k + 2] * 3;
        const e1x = P[b] - P[a], e1y = P[b + 1] - P[a + 1], e1z = P[b + 2] - P[a + 2];
        const e2x = P[c] - P[a], e2y = P[c + 1] - P[a + 1], e2z = P[c + 2] - P[a + 2];
        const hx = d[1] * e2z - d[2] * e2y, hy = d[2] * e2x - d[0] * e2z, hz = d[0] * e2y - d[1] * e2x;
        const det = e1x * hx + e1y * hy + e1z * hz;
        if (Math.abs(det) < 1e-12) continue;
        const f = 1 / det, sx = o[0] - P[a], sy = o[1] - P[a + 1], sz = o[2] - P[a + 2];
        const u = f * (sx * hx + sy * hy + sz * hz);
        if (u < 0 || u > 1) continue;
        const qx = sy * e1z - sz * e1y, qy = sz * e1x - sx * e1z, qz = sx * e1y - sy * e1x;
        const v = f * (d[0] * qx + d[1] * qy + d[2] * qz);
        if (v < 0 || u + v > 1) continue;
        const t = f * (e2x * qx + e2y * qy + e2z * qz);
        if (t > 1e-6 && t < best) { best = t; bi = k; }
      }
      if (bi < 0) return null;
      const st = holo.styles[S[I[bi]]], pi = st ? st[6] : -1;
      return pi >= 0 ? { id: geo.parts[pi].id } : null;
    };
    const finishPick = (px, py, w, h) => {
      const hit = triPick(px, py, w, h) || holo.pickPart(px, py, w, h, hasSurface);
      if (!hit) return null;
      const pi = geo.parts.findIndex((q) => q.id === hit.id), p = geo.parts[pi];
      const id = localId(p), pattern = id.includes("-") ? id.replace(/-[^-]*$/, "-*") : null;
      const re = pattern ? globRe(pattern) : null;
      const siblings = re ? geo.parts.filter((q) => q.placement === p.placement && re.test(localId(q))).length : 1;
      const si = holo.styles.findIndex((st) => st[6] === pi);
      const colour = si >= 0 && geo.style_colors && geo.style_colors[si] ? String(geo.style_colors[si]).toLowerCase() : null;
      const recs = geo.world ? geo.world.placements : [], rec = recs.find((q) => q.id === p.placement);
      const shared = rec ? recs.filter((q) => q.construct === rec.construct).map((q) => q.id) : [];
      // the material it belongs to in its construct's map (in a world, named "<placement>: <name>")
      const matOf = (q) => { const m = (geo.part_materials || {})[q.id]; return m && q.placement && m.startsWith(q.placement + ": ") ? m.slice(q.placement.length + 2) : m || null; };
      const material = matOf(p), together = material ? geo.parts.filter((q) => q.placement === p.placement && matOf(q) === material).length : 0;
      return { part: id, placement: p.placement || null, label: p.label || id, pattern: siblings > 1 ? pattern : null, siblings,
               material, together,
               color: colour, finish: (geo.part_finishes || {})[p.id] || null, shared, title: rec ? rec.title : null };
    };
    let finDown = null;
    canvas.addEventListener("pointerdown", (e) => { finDown = holo.fin.on ? [e.clientX, e.clientY] : null; });
    canvas.addEventListener("pointerup", (e) => {
      if (!holo.fin.on || !finDown || Math.hypot(e.clientX - finDown[0], e.clientY - finDown[1]) > 5) return;
      const r = canvas.getBoundingClientRect(), pick = finishPick(e.clientX - r.left, e.clientY - r.top, r.width, r.height);
      holo.fin.placement = pick ? pick.placement : null;
      try { if (window.HOLO.onFinish) window.HOLO.onFinish(pick); } catch (err) { /* the host went away */ }
    });

    const hover = el("div", "hover"); overlay.appendChild(hover);
    // interaction
    let drag = null, lastInput = -1e9;
    canvas.addEventListener("pointerdown", (e) => {
      drag = { x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY }; try { canvas.setPointerCapture(e.pointerId); } catch (err) { /* a pen or touch already gone: drag without capture */ }
      if (!holo.userCamera) holo.userCamera = holo.cameraAt(now(), holo.cameraFor(opt.view));
      if (!arrangeOn()) return;
      const r = canvas.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top;
      const hits = holo.pickPlacements(px, py, r.width, r.height);
      if (!hits.length) return;   // empty space: the camera turns as ever
      let pick = hits[0];
      if (lastPick && Math.hypot(px - lastPick.x, py - lastPick.y) < 5 && hits.length > 1) {   // the same spot again: the one behind
        const i = hits.findIndex((h) => h.id === holo.arr.sel);
        if (i >= 0) pick = hits[(i + 1) % hits.length];
      }
      lastPick = { x: px, y: py };
      if (e.metaKey || e.ctrlKey) {   // one more chosen (or one less), to move together
        if (holo.arr.multi.has(pick.id) && holo.arr.multi.size > 1) { holo.arr.multi.delete(pick.id); if (holo.arr.sel === pick.id) holo.arr.sel = [...holo.arr.multi][0]; }
        else { if (holo.arr.sel) holo.arr.multi.add(holo.arr.sel); holo.arr.multi.add(pick.id); holo.arr.sel = pick.id; }
        drag = null; checkHits(true); arrangeTell(); kick(); return;
      }
      if (!holo.arr.multi.has(pick.id)) holo.arr.multi = new Set([pick.id]);
      holo.arr.sel = pick.id;
      remember();
      const ed = editOf(pick.id);
      const skip = new Set(geo.world.placements.filter((q) => holo.arr.multi.has(q.id) || q.id === pick.id || [...holo.arr.multi].some((m) => holo.carriedBy(q.id, m))).map((q) => q.id));
      const mo = holo.placeMotion(pick.id), P3 = [ed.pivot[0], holo.bottomOf(pick.id), ed.pivot[1]];
      const now3 = V.add([0, 1, 2].map((i) => mo.R[i][0] * P3[0] + mo.R[i][1] * P3[1] + mo.R[i][2] * P3[2]), mo.t);
      // where the pointer took hold, at the level it stands on: its middle keeps that small offset from the pointer
      const g0 = groundAt(px, py, now3[1]);
      drag.place = { id: pick.id, y: pick.point[1], start: groundAt(px, py, pick.point[1]), move0: ed.move.slice(), turn0: ed.turn, turning: e.shiftKey,
                     skip, P3, offset: g0 ? [now3[0] - g0[0], now3[2] - g0[2]] : [0, 0], last: now3,
                     others: [...holo.arr.multi].filter((m) => m !== pick.id).map((m) => [m, editOf(m).move.slice(), editOf(m).turn]) };
      hover.style.display = "none";
      arrangeTell(); kick();
    });
    let hoverAt = 0;
    canvas.addEventListener("pointermove", (e) => {
      if (!drag && arrangeOn() && performance.now() - hoverAt > 60) {   // what a click would choose, named
        hoverAt = performance.now();
        const r = canvas.getBoundingClientRect(), hits = holo.pickPlacements(e.clientX - r.left, e.clientY - r.top, r.width, r.height);
        const rec = hits.length && geo.world.placements.find((q) => q.id === hits[0].id);
        hover.textContent = rec ? String(rec.label || rec.title || rec.id) : "";
        hover.style.display = rec ? "block" : "none";
        hover.style.left = (e.clientX - r.left + 14) + "px"; hover.style.top = (e.clientY - r.top + 12) + "px";
      } else if (!arrangeOn()) hover.style.display = "none";
      if (!drag) return;
      if (drag.place) {
        const pl = drag.place, ed = editOf(pl.id);
        const rr = canvas.getBoundingClientRect();
        const surf = !pl.turning && !e.altKey ? holo.surfaceAt(e.clientX - rr.left, e.clientY - rr.top, rr.width, rr.height, pl.skip) : null;
        if (pl.turning) {
          ed.turn = pl.turn0 + (e.clientX - drag.x0) * 0.5;
          if (holo.arr.snap) ed.turn = Math.round(ed.turn / 15) * 15;
        } else if (surf) {   // it rides on what is under the pointer: its bottom on that top, its middle where the pointer is
          let W = [surf.point[0] + pl.offset[0], surf.point[1], surf.point[2] + pl.offset[1]];
          if (surf.side) {   // the pointer is on a wall: it keeps its level, just this side of the wall
            const level = pl.P3[1] + ed.move[1], r2 = holo.rayAt(e.clientX - rr.left, e.clientY - rr.top, rr.width, rr.height);
            const back = r2 ? [r2.d[0], r2.d[2]] : [0, 0], n = Math.hypot(back[0], back[1]) || 1;
            W = [surf.point[0] - back[0] / n * 0.25 + pl.offset[0], level, surf.point[2] - back[1] / n * 0.25 + pl.offset[1]];
          }
          if (holo.arr.snap) W = [Math.round(W[0] * 4) / 4, W[1], Math.round(W[2] * 4) / 4];   // a quarter-metre grid
          const r0 = geo.world.placements.find((q) => q.id === pl.id), host = r0 && r0.on ? String(r0.on).split("/")[0] : null;
          const hm = host ? holo.placeMotion(host) : { R: [[1, 0, 0], [0, 1, 0], [0, 0, 1]], t: [0, 0, 0] };
          const q = V.sub(W, hm.t), loc = [0, 1, 2].map((j) => hm.R[0][j] * q[0] + hm.R[1][j] * q[1] + hm.R[2][j] * q[2]);
          ed.move = [loc[0] - pl.P3[0], loc[1] - pl.P3[1], loc[2] - pl.P3[2]];
        }
        else if (pl.start) {
          const r = canvas.getBoundingClientRect(), g = groundAt(e.clientX - r.left, e.clientY - r.top, pl.y);
          if (g) { const d = local(pl.id, [g[0] - pl.start[0], 0, g[2] - pl.start[2]]); ed.move = [pl.move0[0] + d[0], pl.move0[1], pl.move0[2] + d[2]]; }
        }
        if (pl.others.length) {   // the others chosen move as the one held, and turn as it turns, each about itself
          const mo = holo.placeMotion(pl.id), cur = V.add([0, 1, 2].map((i) => mo.R[i][0] * pl.P3[0] + mo.R[i][1] * pl.P3[1] + mo.R[i][2] * pl.P3[2]), mo.t);
          const dw = V.sub(cur, pl.last), dt = ed.turn - pl.turn0;
          for (const [m, move0, turn0] of pl.others) {
            const d = local(m, dw), em = editOf(m);
            em.move = [move0[0] + d[0], move0[1] + d[1], move0[2] + d[2]]; em.turn = turn0 + dt;
          }
        }
        checkHits(); lastInput = performance.now(); arrangeTell(); kick();
        return;
      }
      const c = holo.userCamera;
      c.yaw -= (e.clientX - drag.x) * 0.35; c.pitch = Math.max(-80, Math.min(85, c.pitch + (e.clientY - drag.y) * 0.3));
      drag = { x: e.clientX, y: e.clientY }; lastInput = performance.now(); kick();
    });
    canvas.addEventListener("pointerup", () => { if (drag && drag.place) { checkHits(true); arrangeTell(); } drag = null; });
    canvas.addEventListener("pointerleave", () => { hover.style.display = "none"; });
    // the keyboard follows the pointer into the picture (inside an app's frame, keys only reach a focused page)
    canvas.tabIndex = 0;
    const grabKeys = () => { try { if (document.activeElement !== canvas) canvas.focus({ preventScroll: true }); } catch (err) { /* nothing to focus */ } };
    canvas.addEventListener("pointerenter", grabKeys);
    canvas.addEventListener("pointerdown", grabKeys);
    // set in a page (an iframe), the wheel scrolls the page until the construct is clicked, then zooms it until the
    // pointer leaves: a page never stops scrolling under a construct it passes over
    let embedded = false;
    try { embedded = window.self !== window.top; } catch (err) { embedded = true; }
    let engaged = !embedded;
    canvas.addEventListener("pointerdown", () => { engaged = true; });
    canvas.addEventListener("pointerleave", () => { if (embedded) engaged = false; });
    canvas.addEventListener("wheel", (e) => {
      if (!engaged) return;
      e.preventDefault();
      if (!holo.userCamera) holo.userCamera = holo.cameraAt(now(), holo.cameraFor(opt.view));
      const c = holo.userCamera, nd = c.dist * Math.exp(e.deltaY * 0.0012), floor = Math.max(0.04, Math.min(holo.R, c.focus || holo.R) * 0.03);
      if (e.deltaY < 0 && nd < floor) {   // as close as it goes: the camera walks on, through, into what is ahead
        const y = c.yaw * Math.PI / 180, pt = c.pitch * Math.PI / 180;
        const ahead = [-Math.sin(y) * Math.cos(pt), -Math.sin(pt), -Math.cos(y) * Math.cos(pt)];
        c.target = V.add(c.target, V.mul(ahead, Math.max(c.dist - nd, floor * 0.25)));
      } else c.dist = Math.max(floor, nd);
      lastInput = performance.now(); kick();
    }, { passive: false });
    // double-click: the camera turns about what was clicked, close enough to see it
    // a world drawn as an overview (each construct without its detail parts, docs/WORLDS.md): a double-click opens the
    // construct under it whole, its own page over the world; ← WORLD (or Esc) comes back, where the world was left
    const overview = !!(geo.world && geo.world.detail === "overview");
    const memberBox = el("div", "member");
    let memberOpen = null;
    function openMember(id) {
      const rec = overview && geo.world.placements.find((r) => r.id === id);
      const page = rec && rec.detail && rec.detail.page;
      if (!page) return false;
      // a host that shows the page from text (Hermes's card) has no folder beside it: it opens the member itself
      if (window.HOLO && typeof window.HOLO.onMember === "function") {
        window.HOLO.onMember({ placement: id, member: page.split("/")[1], label: String(rec.label || rec.id) });
        return true;
      }
      memberBox.textContent = "";
      const bar = el("div", "bar");
      bar.appendChild(el("span", "", String(rec.label || rec.id).toUpperCase() + ", SHOWN WHOLE"));
      const back = el("button", "", "\u2190 WORLD");
      back.addEventListener("click", closeMember);
      bar.appendChild(back);
      const link = el("a", "", "ITS OWN PAGE \u2197");
      link.href = page; link.target = "_blank"; link.rel = "noopener";
      bar.appendChild(link);
      const h = window.HOLO && window.HOLO.history, period = h && h.current ? h.current() : null;
      const frame = document.createElement("iframe");
      frame.title = String(rec.label || rec.id) + ", whole";
      frame.src = page + "?tour=0" + (period ? "&period=" + encodeURIComponent(period) : "");
      memberBox.appendChild(frame);
      memberBox.appendChild(bar);
      memberBox.classList.add("open");
      memberOpen = id;
      return true;
    }
    function closeMember() {
      if (!memberOpen) return false;
      memberBox.classList.remove("open"); memberBox.textContent = ""; memberOpen = null;
      kick(); return true;
    }
    if (overview) {
      document.body.appendChild(memberBox);
      caption.appendChild(el("div", "meta", "OVERVIEW: EACH CONSTRUCT WITHOUT ITS DETAIL. DOUBLE-CLICK ONE TO SEE IT WHOLE"));
    }
    canvas.addEventListener("dblclick", (e) => {
      const r = canvas.getBoundingClientRect(), hit = holo.pickPart(e.clientX - r.left, e.clientY - r.top, r.width, r.height);
      if (!hit) return;
      if (overview) {
        const part = geo.parts.find((p) => p.id === hit.id);
        if (part && part.placement && openMember(part.placement.split("/")[0])) return;
      }
      if (!holo.userCamera) holo.userCamera = holo.cameraAt(now(), holo.cameraFor(opt.view));
      const c = holo.userCamera;
      c.target = hit.point; c.focus = Math.max(0.05, hit.radius); c.dist = Math.max(0.15, Math.min(c.dist, hit.radius * 3.2));
      lastInput = performance.now(); kick();
    });
    // flying: the arrow keys across the ground, Space up, Shift down (held); Alt goes faster. With a construct chosen
    // while arranging, the arrows move it instead
    const held = new Set();
    const flyKey = (e) => (e.key === " " ? " " : e.key === "Shift" ? "shift" : e.key.length === 1 ? e.key.toLowerCase() : e.key);
    const FLY = new Set(["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", " ", "shift"]);
    let flyAt = 0;
    const fly = (t) => {
      if (!held.size || !holo.userCamera) { flyAt = 0; return; }
      const dt = flyAt ? Math.min(0.1, (t - flyAt) / 1000) : 0; flyAt = t;
      const c = holo.userCamera, y = c.yaw * Math.PI / 180;
      const fwd = [-Math.sin(y), 0, -Math.cos(y)], right = [Math.cos(y), 0, -Math.sin(y)];
      let m = [0, 0, 0];
      if (held.has("ArrowUp")) m = V.add(m, fwd); if (held.has("ArrowDown")) m = V.sub(m, fwd);
      if (held.has("ArrowRight")) m = V.add(m, right); if (held.has("ArrowLeft")) m = V.sub(m, right);
      if (held.has(" ")) m[1] += 1; if (held.has("shift")) m[1] -= 1;
      // about a third of the distance to what you look at, a second: a room at walking pace, a city at a car's
      const speed = Math.max(0.25, Math.min(25, c.dist * 0.32)) * (held.has("Alt") ? 3 : 1);
      c.target = V.add(c.target, V.mul(m, speed * dt));
      lastInput = performance.now();
    };
    window.addEventListener("keyup", (e) => { held.delete(flyKey(e)); if (e.key === "Alt") held.delete("Alt"); });
    window.addEventListener("blur", () => held.clear());
    window.addEventListener("keydown", (e) => {
      if (memberOpen) { if (e.key === "Escape") closeMember(); return; }
      if ((e.metaKey || e.ctrlKey) && (e.key === "z" || e.key === "Z") && arrangeOn()) { stepBack(!e.shiftKey); e.preventDefault(); return; }
      if (e.metaKey || e.ctrlKey) return;
      if (arrangeOn() && (e.key === "n" || e.key === "N")) { holo.arr.snap = !holo.arr.snap; arrangeTell(); return; }
      const fk = flyKey(e);
      if (e.key === "?") { toggleKeys(); return; }
      // with a construct chosen while arranging, the arrows and Shift belong to it
      const chosen = arrangeOn() && holo.arr.sel;
      if (FLY.has(fk) && !(chosen && fk !== " ") && !drag) {
        if (!holo.userCamera) holo.userCamera = holo.cameraAt(now(), holo.cameraFor(opt.view));
        held.add(fk); if (e.altKey) held.add("Alt");
        e.preventDefault(); kick(); return;
      }
      if (geo.world && (e.key === "a" || e.key === "A" || e.key === "g" || e.key === "G")) { setArrange(!arrangeOn()); return; }
      if (arrangeOn()) {
        const sel = holo.arr.sel;
        if (e.key === "Escape") { holo.arr.sel = null; holo.arr.multi.clear(); holo.arr.hits = []; arrangeTell(); kick(); return; }
        if (sel) {
          const k = holo.stepScale(sel), ed = editOf(sel), step = (e.shiftKey ? 1 : e.altKey ? 0.01 : 0.1) * k, c = holo.userCamera || holo.lastCamera;
          const yaw = (c ? c.yaw : 0) * Math.PI / 180;
          const fwd = [-Math.sin(yaw), 0, -Math.cos(yaw)], right = [Math.cos(yaw), 0, -Math.sin(yaw)];
          let w = null;
          if (e.key === "ArrowUp") w = V.mul(fwd, step); else if (e.key === "ArrowDown") w = V.mul(fwd, -step);
          else if (e.key === "ArrowRight") w = V.mul(right, step); else if (e.key === "ArrowLeft") w = V.mul(right, -step);
          const all = holo.arr.multi.size > 1 ? [...holo.arr.multi] : [sel];
          if (["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "q", "Q", "e", "E", "PageUp", "PageDown", "Backspace", "Delete"].includes(e.key)) remember();
          if (w) { for (const id of all) { const d = local(id, w), em = editOf(id); em.move = [em.move[0] + d[0], em.move[1], em.move[2] + d[2]]; } }
          else if (e.key === "q" || e.key === "Q") all.forEach((id) => { editOf(id).turn += e.shiftKey ? 1 : 15; });
          else if (e.key === "e" || e.key === "E") all.forEach((id) => { editOf(id).turn -= e.shiftKey ? 1 : 15; });
          else if (e.key === "PageUp") all.forEach((id) => { editOf(id).move[1] += (e.shiftKey ? 0.5 : 0.05) * k; });
          else if (e.key === "PageDown") all.forEach((id) => { editOf(id).move[1] -= (e.shiftKey ? 0.5 : 0.05) * k; });
          else if (e.key === "Backspace" || e.key === "Delete") all.forEach((id) => { delete holo.arr.edits[id]; });
          else w = false;
          if (w !== false) { e.preventDefault(); checkHits(true); lastInput = performance.now(); arrangeTell(); kick(); return; }
        }
      }
      const views = ["hero", "front", "side", "back", "top", "three-quarter"];
      if (e.key >= "1" && e.key <= "6") { opt.view = views[+e.key - 1]; holo.userCamera = null; }
      else if (e.key === "r" || e.key === "R") { clock0 = performance.now(); frozen = null; paused = false; holo.userCamera = null; }
      else if (e.key === "m" || e.key === "M") { opt.reduced = !opt.reduced; holo.opt.reduced = opt.reduced; holo.schedule = holo.buildSchedule(); }
      else if (e.key === "p" || e.key === "P") { opt.mode = opt.mode === "provenance" ? "light" : "provenance"; holo.opt.mode = opt.mode; setUi(); }
      else if ((e.key === "s" || e.key === "S" || e.key === "o" || e.key === "O") && holo.solid) { opt.solid = !opt.solid; holo.opt.solid = opt.solid; setUi(); }
      else if (e.key === "f" || e.key === "F") skip();
      else if (e.key === "l" || e.key === "L") { opt.labels = !opt.labels; }
      else if (e.key === "t" || e.key === "T") { opt.text = !opt.text; }
      else if (e.key === ".") { if (paused) { clock0 += performance.now() - pausedStamp; paused = false; } else { pausedAt = now(); pausedStamp = performance.now(); paused = true; } e.preventDefault(); }
      else return;
      kick();
    });
    let pausedStamp = 0;
    const keysBox = el("div", "keys");
    [["Drag", "turn around"], ["Wheel", "closer, then on through"], ["Double-click", geo.world && geo.world.detail === "overview" ? "see that construct whole" : "look at that part"], ["Arrows", "fly across"],
     ["Space / Shift", "up / down (Alt: faster)"], ["F", "finish the assembly"], ["R", "replay"], ["1–6", "front, side, back, top…"],
     ["P", "how each part is known"], ["S", "solid"], ["L / T", "labels / printed text"], [".", "pause"]]
      .concat(geo.world ? [["A", "arrange: click one, drag it onto anything; Q/E or Shift-drag turn; PgUp/PgDn lift; ⌫ put back"]] : [])
      .forEach(([k, v]) => { const row = el("div", "row"); row.appendChild(el("b", "", k)); row.appendChild(el("span", "", v)); keysBox.appendChild(row); });
    overlay.appendChild(keysBox);
    function toggleKeys() { keysBox.classList.toggle("open"); }
    // F: the assembly done at once, everything in place and open to look at
    function skip() { const end = Math.max(holo.assemblyTimes().end, 0) + 0.05; frozen = null; paused = false; clock0 = performance.now() - end * 1000; kick(); }
    // a kiosk (?return=1): after a while untouched the presentation returns to its own camera
    if (opt.idleReturn) setInterval(() => { if (holo.userCamera && !arrangeOn() && performance.now() - lastInput > 25000) { holo.userCamera = null; kick(); } }, 2000);

    let raf = 0, lastFrame = 0, running = false;
    function loop(ts) {
      raf = 0;
      const interval = opt.fps > 0 ? 1000 / opt.fps : 0;
      fly(ts);
      if (ts - lastFrame >= interval - 1) { lastFrame = ts; frame(); }
      const still = (frozen !== null || paused || (opt.reduced && !holo.userCamera)) && !held.size;
      // a construct opened whole over the world: the world, hidden under it, is not drawn meanwhile
      if (!still && !document.hidden && !memberOpen) raf = requestAnimationFrame(loop); else running = false;
    }
    function kick() { if (!raf) { running = true; raf = requestAnimationFrame(loop); } }
    window.addEventListener("resize", () => { resize(); kick(); });
    document.addEventListener("visibilitychange", () => { if (!document.hidden) kick(); });

    // a view that belongs to a period (the world's "now", a construct's "then-andrikou") shows that period too, as
    // the page opened on it does (?view=now); a period named in the address keeps a capture on it
    function toView(id, instant) {
      opt.view = id; holo.userCamera = null;
      const h = window.HOLO && window.HOLO.history;
      if (h && h.forView) h.forView(id, instant);
    }
    const artLoads = holo.art.map((a) => a.loading).filter(Boolean);
    const ready = Promise.all(artLoads).then(() => { frame(); kick(); document.body.setAttribute("data-ready", "1"); });
    // a world in pieces: nearest the first picture's camera first, each drawn as it arrives; data-loaded when all are in
    const loaded = !piecesPending() ? ready.then(() => document.body.setAttribute("data-loaded", "1")) : ready.then(() => {
      const eye = holo.matrices(holo.lastCamera || holo.cameraFor(opt.view), 1).eye;
      return holo.loadPieces(eye, () => kick());
    }).then(() => { setUi(); frame(); kick(); document.body.setAttribute("data-loaded", "1"); }, (err) => {
      document.body.setAttribute("data-error", String(err.message || err)); overlay.appendChild(el("pre", "error", String(err.message || err)));
    });
    window.HOLO = {
      ready, loaded, hologram: holo,
      kick() { kick(); },   // draw again (an extra that changes what is shown: history.js)
      renderAt(t, o) { o = o || {}; frozen = t; if (o.view) toView(o.view, true); if (o.mode) { opt.mode = o.mode; holo.opt.mode = o.mode; setUi(); }
        if (o.reduced !== undefined) { opt.reduced = o.reduced; holo.opt.reduced = o.reduced; holo.schedule = holo.buildSchedule(); }
        if (o.sheet !== undefined) opt.sheet = o.sheet;
        if (o.open !== undefined) { opt.open = o.open; holo.opt.open = o.open; }
        if (o.solid !== undefined) { opt.solid = !!o.solid; holo.opt.solid = opt.solid; setUi(); }
        if (o.text !== undefined) opt.text = !!o.text;
        ["build", "highlight", "fly", "reveal", "from"].forEach((k) => { if (o[k] !== undefined) holo.opt[k === "build" ? "buildTo" : k] = o[k]; });
        frame(); return true; },
      camera() { const c = holo.lastCamera; return c ? { target: c.target, yaw: c.yaw, pitch: c.pitch, dist: c.dist, fov: c.fov, focus: c.focus, mode: opt.mode, solid: !!opt.solid } : null; },
      project(p) { const c = holo.lastVP && project(holo.lastVP, p); const r = canvas.getBoundingClientRect();
        return c ? [(c[0] * 0.5 + 0.5) * r.width, (0.5 - c[1] * 0.5) * r.height] : null; },
      fitted(view) { const c = holo.cameraFor(view || "hero"); return { target: c.target, yaw: c.yaw, pitch: c.pitch, dist: c.dist }; },
      timeline() { const op = holo.openTimes(); return { assembly: holo.assemblyTimes(), open: op, settled: Math.max(holo.assemblyTimes().end, op.end), events: holo.schedule.slice(0, 24) }; },
      // the page's actions by name, so a host's buttons never depend on which key does what
      action(name) {
        if (name === "solid") { if (!holo.solid) return false; opt.solid = !opt.solid; holo.opt.solid = opt.solid; setUi(); }
        else if (name === "provenance") { opt.mode = opt.mode === "provenance" ? "light" : "provenance"; holo.opt.mode = opt.mode; setUi(); }
        else if (name === "replay") { clock0 = performance.now(); frozen = null; paused = false; }
        else if (name === "skip") skip();
        else if (name === "home") { opt.view = "hero"; holo.userCamera = null; }
        else if (name === "fit-current-period") { return !!(window.HOLO.history && window.HOLO.history.fit()); }
        else if (name === "keys") toggleKeys();
        else return false;
        kick(); return true;
      },
      views() {
        const own = (geo.presentation.views || []).map((v) => ({ id: v.id, label: String(v.label || v.id) }));
        const builtin = [["hero", "Whole"], ["front", "Front"], ["side", "Side"], ["back", "Back"], ["top", "Top"]].map(([id, label]) => ({ id, label }));
        return geo.world ? [builtin[0]].concat(own) : builtin.concat(own.filter((v) => !builtin.some((b) => b.id === v.id)));
      },
      view(id) { if (!(id === "hero" || ["front", "side", "back", "top", "three-quarter"].includes(id) || (geo.presentation.views || []).some((v) => v.id === id))) return false;
        toView(id); kick(); return true; },
      // a world arranged by hand: on/off, the changes so far, put everything back; onArrange hears every change
      arrange: {
        set(on) { setArrange(on); return arrangeOn(); },
        changes() { return holo.arrangeChanges(); },
        reset() { remember(); holo.arr.edits = {}; holo.arr.sel = null; holo.arr.multi.clear(); holo.arr.hits = []; arrangeTell(); kick(); return true; },
        select(id) { if (!holo.arrangeable(id)) return false; holo.arr.sel = id; editOf(id); arrangeTell(); kick(); return true; },
        turn(deg) { const id = holo.arr.sel; if (!id || typeof deg !== "number") return false; remember();
          (holo.arr.multi.size > 1 ? [...holo.arr.multi] : [id]).forEach((x) => { editOf(x).turn += deg; }); checkHits(true); arrangeTell(); kick(); return true; },
        lift(m) { const id = holo.arr.sel; if (!id || typeof m !== "number") return false; remember();
          (holo.arr.multi.size > 1 ? [...holo.arr.multi] : [id]).forEach((x) => { editOf(x).move[1] += m; }); checkHits(true); arrangeTell(); kick(); return true; },
        putBack() { const id = holo.arr.sel; if (!id) return false; remember();
          (holo.arr.multi.size > 1 ? [...holo.arr.multi] : [id]).forEach((x) => { delete holo.arr.edits[x]; }); checkHits(true); arrangeTell(); kick(); return true; },
        liftStep(n) { const id = holo.arr.sel; if (!id || typeof n !== "number") return false; return this.lift(n * 0.25 * holo.stepScale(id)); },
        undo() { return stepBack(true); },
        redo() { return stepBack(false); },
        snap(on) { holo.arr.snap = on === undefined ? !holo.arr.snap : !!on; arrangeTell(); return holo.arr.snap; },
        edit(id, change) { if (!holo.arrangeable(id) || !change) return false; const ed = editOf(id);
          if (Array.isArray(change.move) && change.move.length === 3) ed.move = change.move.map(Number);
          if (typeof change.turn === "number") ed.turn = change.turn; arrangeTell(); kick(); return true; },
      },
      onArrange: null,
      // Finish (the card's): on/off, a colour tried on parts by their ids or patterns (in a world, of the placement
      // last clicked), and onFinish, told each part clicked
      finish: {
        set(on) { setFinish(on); return holo.fin.on; },
        on() { return holo.fin.on; },
        preview(patterns, colour, placement, material) {
          const done = this._preview(patterns, colour, placement, material);
          kick();   // the colour shows at once, not at the next move of the camera
          return done;
        },
        _preview(patterns, colour, placement, material) {
          if (!patterns && !material) return holo.previewColours(null);
          const res = (patterns || []).map(globRe), rgb = hex(colour);
          const where = placement === undefined || placement === null ? holo.fin.placement : placement;
          const mats = geo.part_materials || {};
          return holo.previewColours((pi) => { const p = geo.parts[pi];
            if (where && p.placement !== where) return false;
            if (material) { const m = mats[p.id]; return m === material || (p.placement && m === p.placement + ": " + material); }
            return res.some((re) => re.test(localId(p))); }, rgb);
        },
      },
      onFinish: null,
      // a world drawn as an overview: a placement opened whole over the world (its own page), and back
      member(id) { return id === null || id === undefined ? closeMember() : openMember(id); },
      memberOpen() { return memberOpen; },
      onMember: null,
    };
    if (geo.world) { overlay.appendChild(arrangeBox); arrangeTell(); }
  }

  window.HologramViewer = { Hologram, boot, PALETTES };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot); else boot();
})();
