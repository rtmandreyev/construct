"""Geometry primitives for Construct scenes (format construct-scene, version 2).

Every primitive is built in its own local frame (metres, Y up) and returns a Mesh:
line segments with an edge class, translucent triangles and sprite points. Nothing
here knows about certainty, colour or animation: scene.py assigns those. Pure
standard library and deterministic: the same parameters always give the same bytes.

Edge classes say what a line is to the object, which decides how strongly it draws:
  OUTLINE  the primary silhouette and construction edges
  CONTOUR  secondary rings, meridians and section lines that model a curved surface
  DETAIL   fine hatching and small repeated detail (fades first with distance)
"""

import math

OUTLINE, CONTOUR, DETAIL = 0, 1, 2


class Mesh:
    __slots__ = ("lines", "tris", "points")

    def __init__(self):
        self.lines = []   # (a, b, edge_class)
        self.tris = []    # (a, b, c)
        self.points = []  # (p, sprite_shape)

    def line(self, a, b, cls=OUTLINE):
        self.lines.append((tuple(a), tuple(b), cls))

    def loop(self, pts, cls=OUTLINE, closed=True):
        n = len(pts)
        for i in range(n if closed else n - 1):
            self.line(pts[i], pts[(i + 1) % n], cls)

    def quad(self, a, b, c, d):
        self.tris.append((tuple(a), tuple(b), tuple(c)))
        self.tris.append((tuple(a), tuple(c), tuple(d)))

    def extend(self, other):
        self.lines.extend(other.lines)
        self.tris.extend(other.tris)
        self.points.extend(other.points)


# ---------------------------------------------------------------------------- helpers

def _ring(radius_x, radius_z, y, n, start=0.0):
    return [(radius_x * math.cos(start + 2 * math.pi * i / n), y,
             radius_z * math.sin(start + 2 * math.pi * i / n)) for i in range(n)]


def _every(n, wanted):
    """Indices spread evenly over n for `wanted` items (at least 1, at most n)."""
    wanted = max(1, min(n, wanted))
    return sorted({int(round(i * n / wanted)) % n for i in range(wanted)})


def catmull_rom(points, samples_per_span):
    """A smooth curve through the points (centripetal-free uniform Catmull-Rom)."""
    if len(points) < 3:
        return [tuple(p) for p in points]
    pts = [points[0]] + list(points) + [points[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[i + 1], pts[i + 2]
        for s in range(samples_per_span):
            t = s / samples_per_span
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t
                                    + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                                    + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3) for k in range(3)))
    out.append(tuple(points[-1]))
    return out


def corner_smooth(points, samples_per_span, corners=()):
    """A smooth curve through the points (Catmull-Rom, as 1.3 drew every tube) that keeps the corners it is given:
    `corners` are the indices of interior points where the path turns sharply (a ridge, a downpipe's elbow, a pointed
    arch). Each run between them is smoothed on its own, so it bends there and never bulges off its points (a 3-point
    ridge swept through its corner bowed 0.75 m). Which points are corners is the author's to say (a tube's
    `corners`): no turn angle can decide it, for a curve sampled coarsely turns as sharply at its points as some
    corners do (measured: Saturn's plume jets 54 degrees, a power loom 70, both meant smooth)."""
    pts = [tuple(p) for p in points]
    if len(pts) < 3:
        return pts
    cut = [0] + sorted({int(i) for i in corners if 0 < int(i) < len(pts) - 1}) + [len(pts) - 1]
    if len(cut) == 2:
        return catmull_rom(pts, samples_per_span)
    out = []
    for s, e in zip(cut, cut[1:]):
        run = pts[s:e + 1]
        seg = catmull_rom(run, samples_per_span) if len(run) >= 3 else run
        out.extend(seg if not out else seg[1:])
    return out


def dev_turn_corners(points, corner_deg=45.0):
    """The corners a 1.4.0.dev engine (4377ef5, 16 Nov 2026, to 468ba96, 1 Dec) kept by itself: every inner point where
    the path turns by more than 45 degrees (a zero-length span never does). Not a rule of 1.4 (no angle decides a
    corner, see corner_smooth): only what reproduces the scenes authored on those engines (`construct
    migrate-corners`). 45 is that engine's number, kept to reproduce it exactly, not a design choice."""
    pts = [tuple(p) for p in points]
    out = []
    for i in range(1, len(pts) - 1):
        a, b = _sub(pts[i], pts[i - 1]), _sub(pts[i + 1], pts[i])
        la, lb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
        if la < 1e-12 or lb < 1e-12:
            continue
        cos = max(-1.0, min(1.0, sum(a[k] * b[k] for k in range(3)) / (la * lb)))
        if math.degrees(math.acos(cos)) > corner_deg:
            out.append(i)
    return out


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    length = math.sqrt(_dot(a, a))
    return (a[0] / length, a[1] / length, a[2] / length) if length > 1e-12 else (0.0, 0.0, 0.0)


def _key(p):
    return (round(p[0], 9), round(p[1], 9), round(p[2], 9))


def _outward(m):
    """Wind a solid primitive's surface outward, in place, and return it: drop the triangles with two corners at
    one point (a pole, the touching corners of a fully rounded section), then turn every triangle over when the
    surface, each open rim closed by a fan about its middle, encloses a negative volume. The winding is what a
    modelling program shows as a face's outside, what a 3D export's normals and a print's inside follow."""
    m.tris = [t for t in m.tris if t[0] != t[1] and t[1] != t[2] and t[0] != t[2]]
    edges = {}
    for t in m.tris:
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            edges[(_key(a), _key(b))] = (a, b)
    rims = [e for k, e in edges.items() if (k[1], k[0]) not in edges]
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b in rims:
        parent[find(_key(a))] = find(_key(b))
    middle = {}
    for a, b in rims:
        for q in (a, b):
            acc = middle.setdefault(find(_key(q)), {})
            acc[_key(q)] = q
    middle = {r: tuple(sum(q[k] for q in pts.values()) / len(pts) for k in range(3)) for r, pts in middle.items()}

    def vol(a, b, c):
        return (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
                + a[2] * (b[0] * c[1] - b[1] * c[0]))
    v = sum(vol(*t) for t in m.tris) + sum(vol(middle[find(_key(a))], b, a) for a, b in rims)
    if v < 0:
        m.tris = [(a, c, b) for a, b, c in m.tris]
    return m


def _polygon_area2(poly):
    return sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
               for i in range(len(poly)))


def triangulate(poly):
    """Ear clipping for a simple polygon [(u, v)]: index triples, counter-clockwise."""
    n = len(poly)
    if n < 3:
        return []
    idx = list(range(n))
    if _polygon_area2(poly) < 0:
        idx.reverse()

    def inside(p, a, b, c):
        d1 = (p[0] - b[0]) * (a[1] - b[1]) - (a[0] - b[0]) * (p[1] - b[1])
        d2 = (p[0] - c[0]) * (b[1] - c[1]) - (b[0] - c[0]) * (p[1] - c[1])
        d3 = (p[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (p[1] - a[1])
        neg = d1 < 0 or d2 < 0 or d3 < 0
        pos = d1 > 0 or d2 > 0 or d3 > 0
        return not (neg and pos)

    out, guard = [], 0
    while len(idx) > 3 and guard < 4 * n * n:
        guard += 1
        clipped = False
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = poly[i0], poly[i1], poly[i2]
            if (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) <= 0:
                continue  # reflex
            if any(inside(poly[j], a, b, c) for j in idx if j not in (i0, i1, i2)):
                continue
            out.append((i0, i1, i2))
            idx.pop(k)
            clipped = True
            break
        if not clipped:
            break  # not simple: give up on the remainder rather than loop
    if len(idx) == 3:
        out.append(tuple(idx))
    return out


# ---------------------------------------------------------------------------- primitives

def box(size, ribs=0):
    """An axis-aligned box centred on the origin; `ribs` adds evenly spaced vertical
    detail lines on the four faces (panels, windows, planks)."""
    hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
    c = [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz),
         (-hx, hy, -hz), (hx, hy, -hz), (hx, hy, hz), (-hx, hy, hz)]
    m = Mesh()
    m.loop(c[0:4])
    m.loop(c[4:8])
    for i in range(4):
        m.line(c[i], c[i + 4])
    for face in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
        m.quad(*(c[i] for i in face))
    for r in range(1, ribs + 1):
        f = r / (ribs + 1)
        x = -hx + 2 * hx * f
        z = -hz + 2 * hz * f
        m.line((x, -hy, hz), (x, hy, hz), DETAIL)
        m.line((x, -hy, -hz), (x, hy, -hz), DETAIL)
        m.line((hx, -hy, z), (hx, hy, z), DETAIL)
        m.line((-hx, -hy, z), (-hx, hy, z), DETAIL)
    return m


def frustum(r0, r1, height, segments=32, ribs=6, caps=True, rings=0):
    """A cylinder (r0 == r1) or truncated cone along +Y from y=0 to y=height."""
    m = Mesh()
    bottom, top = _ring(r0, r0, 0.0, segments), _ring(r1, r1, height, segments)
    if r0 > 0:
        m.loop(bottom)
    if r1 > 0:
        m.loop(top)
    for i in _every(segments, ribs):
        m.line(bottom[i], top[i], CONTOUR)
    for k in range(1, rings + 1):
        f = k / (rings + 1)
        r = r0 + (r1 - r0) * f
        m.loop(_ring(r, r, height * f, segments), DETAIL)
    for i in range(segments):
        j = (i + 1) % segments
        m.quad(bottom[i], bottom[j], top[j], top[i])
        if caps:
            if r0 > 0:
                m.tris.append(((0.0, 0.0, 0.0), bottom[j], bottom[i]))
            if r1 > 0:
                m.tris.append(((0.0, height, 0.0), top[i], top[j]))
    return _outward(m)


def ellipsoid(radii, lat=8, lon=12, segments=32):
    """A sphere/ellipsoid centred on the origin: latitude rings and meridians."""
    rx, ry, rz = radii
    m = Mesh()
    for i in range(1, lat):
        phi = math.pi * i / lat - math.pi / 2
        y, s = ry * math.sin(phi), math.cos(phi)
        m.loop(_ring(rx * s, rz * s, y, segments), OUTLINE if i == lat // 2 else CONTOUR)
    rows = max(lat, 6)
    for j in range(lon):
        th = 2 * math.pi * j / lon
        pts = []
        for i in range(rows + 1):
            phi = math.pi * i / rows - math.pi / 2
            pts.append((rx * math.cos(phi) * math.cos(th), ry * math.sin(phi), rz * math.cos(phi) * math.sin(th)))
        m.loop(pts, CONTOUR, closed=False)
    grid_rows, grid_cols = max(lat, 6), max(segments // 2, 12)
    grid = [[(rx * math.cos(math.pi * i / grid_rows - math.pi / 2) * math.cos(2 * math.pi * j / grid_cols),
              ry * math.sin(math.pi * i / grid_rows - math.pi / 2),
              rz * math.cos(math.pi * i / grid_rows - math.pi / 2) * math.sin(2 * math.pi * j / grid_cols))
             for j in range(grid_cols)] for i in range(grid_rows + 1)]
    grid[0] = [(0.0, -ry, 0.0)] * grid_cols   # each pole one point (a cosine of a right angle is not quite 0)
    grid[-1] = [(0.0, ry, 0.0)] * grid_cols
    for i in range(grid_rows):
        for j in range(grid_cols):
            k = (j + 1) % grid_cols
            m.quad(grid[i][j], grid[i][k], grid[i + 1][k], grid[i + 1][j])
    return _outward(m)


def torus(major, minor, segments=32, sides=10, rings=8):
    """A torus around the Y axis: the tube's circle at `rings` stations and the
    inner, outer, top and bottom circles."""
    m = Mesh()

    def at(u, v):
        return ((major + minor * math.cos(v)) * math.cos(u), minor * math.sin(v),
                (major + minor * math.cos(v)) * math.sin(u))

    for v, cls in ((0.0, OUTLINE), (math.pi, OUTLINE), (math.pi / 2, CONTOUR), (-math.pi / 2, CONTOUR)):
        m.loop([at(2 * math.pi * i / segments, v) for i in range(segments)], cls)
    for i in _every(segments, rings):
        u = 2 * math.pi * i / segments
        m.loop([at(u, 2 * math.pi * k / sides) for k in range(sides)], CONTOUR)
    for i in range(segments):
        for k in range(sides):
            u0, u1 = 2 * math.pi * i / segments, 2 * math.pi * (i + 1) / segments
            v0, v1 = 2 * math.pi * k / sides, 2 * math.pi * (k + 1) / sides
            m.quad(at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1))
    return _outward(m)


def lathe(profile, segments=32, meridians=8, every_ring=True):
    """Revolve a profile [(radius, y), ...] about the Y axis: bottles, towers, domes,
    lamps. Rings at every profile point (the first and last are outline), meridians
    following the profile."""
    m = Mesh()
    rings = [_ring(r, r, y, segments) for r, y in profile]
    for k, (r, y) in enumerate(profile):
        if r <= 1e-9 or any((r, y) == tuple(q) for q in profile[:k]):   # a profile closed by repeating its first
            continue                                                       # point: that ring is drawn once
        edge = k in (0, len(profile) - 1)
        if edge or every_ring:
            m.loop(rings[k], OUTLINE if edge else CONTOUR)
    for i in _every(segments, meridians):
        m.loop([rings[k][i] for k in range(len(profile))], CONTOUR, closed=False)
    for k in range(len(profile) - 1):
        for i in range(segments):
            j = (i + 1) % segments
            m.quad(rings[k][i], rings[k][j], rings[k + 1][j], rings[k + 1][i])
    return _outward(m)


def extrude(profile, height, axis="y", ribs=0, caps=True):
    """Extrude a closed polygon profile [(u, v), ...] by `height`.

    axis "y": the profile lies in XZ (a footprint, u=x, v=z) and rises along +Y.
    axis "z": the profile lies in XY (a front elevation, u=x, v=y) and runs along +Z
              (a gabled house front, a letterform, a bracket).
    axis "x": the profile lies in ZY (u=z, v=y) and runs along +X."""
    def place(u, v, w):
        if axis == "y":
            return (u, w, v)
        if axis == "z":
            return (u, v, w)
        return (w, v, u)

    # a profile closed by repeating its first point (or with a point twice over) has an edge of no length: a side
    # that is not there and a cap that does not close; it is the same outline without the repeat
    profile = [tuple(q) for i, q in enumerate(profile) if tuple(q) != tuple(profile[i - 1])] or [tuple(profile[0])]
    m = Mesh()
    low = [place(u, v, 0.0) for u, v in profile]
    high = [place(u, v, height) for u, v in profile]
    m.loop(low)
    m.loop(high)
    for a, b in zip(low, high):
        m.line(a, b)
    n = len(profile)
    ccw = _polygon_area2(profile) > 0   # the caps are triangulated counter-clockwise: the sides turn with them
    for i in range(n):
        j = (i + 1) % n
        if ccw:
            m.quad(low[i], low[j], high[j], high[i])
        else:
            m.quad(low[i], high[i], high[j], low[j])
        for r in range(1, ribs + 1):
            f = r / (ribs + 1)
            pa = tuple(low[i][k] + (low[j][k] - low[i][k]) * f for k in range(3))
            pb = tuple(high[i][k] + (high[j][k] - high[i][k]) * f for k in range(3))
            m.line(pa, pb, DETAIL)
    if caps:
        for a, b, c in triangulate(profile):
            m.tris.append((low[a], low[c], low[b]))
            m.tris.append((high[a], high[b], high[c]))
    return _outward(m)


def loft_ring(w, y0, y1, wt=None, rnd=0.35, arc=3):
    """One loft section in the XY plane: a trapezoid (half-width `w` at the bottom `y0`, `wt` at
    the top `y1`) with rounded corners, counter-clockwise from the bottom centre."""
    wt = w if wt is None else wt
    corners = [(w, y0), (wt, y1), (-wt, y1), (-w, y0)]
    r = max(0.02, min(1.0, rnd)) * min(w, wt, (y1 - y0) / 2)
    pts = [(0.0, y0)]
    for i, c in enumerate(corners):
        prev, nxt = corners[i - 1] if i else (0.0, y0), corners[(i + 1) % 4] if i < 3 else (0.0, y0)

        def toward(q, d=r):
            dx, dy = q[0] - c[0], q[1] - c[1]
            n = math.hypot(dx, dy) or 1.0
            return (c[0] + dx / n * d, c[1] + dy / n * d)
        a, b = toward(prev), toward(nxt)
        for k in range(arc):
            t = k / (arc - 1)
            pts.append(((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * c[0] + t * t * b[0],
                        (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * c[1] + t * t * b[1]))
    pts.append((0.0, y1))
    # order: bottom centre, bottom-right, top-right, top centre, top-left, bottom-left
    ring = pts[:1 + arc * 2] + [pts[-1]] + pts[1 + arc * 2:-1]
    # fully rounded (the radius the whole of an edge), two corners meet: one point, not two a rounding apart, so the
    # surface between them closes up instead of leaving a sliver (`_outward` drops what collapses)
    tol = 1e-9 * max(abs(w), abs(wt), abs(y1 - y0), 1e-9)
    for i in range(1, len(ring) + 1):
        a, b = ring[i - 1], ring[i % len(ring)]
        if b is not a and abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol:
            ring[i % len(ring)] = a
    return ring


def _monotone_slopes(xs, ys):
    """Fritsch-Carlson slopes: a cubic through the points that never overshoots them."""
    d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(len(xs) - 1)]
    m = [d[0]] + [0.0] * (len(xs) - 2) + [d[-1]]
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] > 0:
            h0, h1 = xs[i] - xs[i - 1], xs[i + 1] - xs[i]
            w1, w2 = 2 * h1 + h0, h1 + 2 * h0
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    return m


def smooth_sections(sections, sub):
    """Loft sections with `sub` steps per span, each value a monotone cubic along z: the sections
    themselves are kept exactly, and nothing between them swells past its neighbours."""
    full = [list(s[:4]) + [s[4] if len(s) > 4 else s[1]] for s in sections]
    zs = [s[0] for s in full]
    curves = [(vals, _monotone_slopes(zs, vals)) for vals in ([s[k] for s in full] for k in range(1, 5))]
    out = []
    for i in range(len(full) - 1):
        h = zs[i + 1] - zs[i]
        for j in range(sub if i < len(full) - 2 else sub + 1):
            t = j / sub
            h00, h10, h01, h11 = 2 * t ** 3 - 3 * t * t + 1, t ** 3 - 2 * t * t + t, -2 * t ** 3 + 3 * t * t, t ** 3 - t * t
            vals = [h00 * v[i] + h10 * h * s[i] + h01 * v[i + 1] + h11 * h * s[i + 1] for v, s in curves]
            out.append([zs[i] + t * h] + vals)
    return out


def loft(sections, rnd=0.35, fine=False):
    """A body lofted along +Z through sections [z, half_width, y_bottom, y_top(, half_width_top)]:
    each section a rounded trapezoid, so the plan (half-widths along the length) and the side
    profile (bottoms and tops) shape it together. Hulls, car bodies, fuselages, glasshouses.
    `fine` (the solid export) passes smoothly between the sections, with rounder corners; its
    lines are still drawn at the given sections only."""
    m = Mesh()
    sub = 4 if fine and len(sections) > 2 else 1
    secs = smooth_sections(sections, sub) if sub > 1 else sections
    rings = [[(x, y, sec[0]) for x, y in loft_ring(sec[1], sec[2], sec[3], sec[4] if len(sec) > 4 else None, rnd,
                                                    6 if fine else 3)]
             for sec in secs]
    n = len(rings[0])
    for i, ring in enumerate(rings):
        if i % sub == 0:
            m.loop(ring, OUTLINE if i in (0, len(rings) - 1) else CONTOUR)
    arc = (n - 2) // 4   # points per rounded corner
    # the keel, the middle of each of the four corners and the crown carry the silhouette
    key = {0, 1 + arc // 2, 1 + arc + arc // 2, n // 2, n // 2 + 1 + arc // 2, n // 2 + 1 + arc + arc // 2}
    for k in range(n):
        m.loop([ring[k] for ring in rings], OUTLINE if k in key else DETAIL, closed=False)
    for ra, rb in zip(rings, rings[1:]):
        for k in range(n):
            j = (k + 1) % n
            m.quad(ra[k], ra[j], rb[j], rb[k])
    for ring, flip in ((rings[0], True), (rings[-1], False)):
        cx = sum(p[0] for p in ring) / n
        cy = sum(p[1] for p in ring) / n
        c = (cx, cy, ring[0][2])
        for k in range(n):
            a, b = ring[k], ring[(k + 1) % n]
            m.tris.append((c, b, a) if flip else (c, a, b))
    return _outward(m)


def _frames(path):
    """Parallel-transport frames along a polyline: (tangent, normal, binormal)."""
    tangents = []
    for i in range(len(path)):
        a = path[max(0, i - 1)]
        b = path[min(len(path) - 1, i + 1)]
        tangents.append(_norm(_sub(b, a)))
    t0 = tangents[0]
    helper = (0.0, 1.0, 0.0) if abs(t0[1]) < 0.9 else (1.0, 0.0, 0.0)
    normal = _norm(_cross(t0, helper))
    frames = []
    for t in tangents:
        normal = _norm(_sub(normal, tuple(t[k] * _dot(normal, t) for k in range(3))))
        if normal == (0.0, 0.0, 0.0):
            helper = (0.0, 1.0, 0.0) if abs(t[1]) < 0.9 else (1.0, 0.0, 0.0)
            normal = _norm(_cross(t, helper))
        frames.append((t, normal, _cross(t, normal)))
    return frames


def tube(path, radii, sides=8, smooth=True, samples=8, ring_every=2, longitudinal=4, caps=False, corners=()):
    """Sweep a circle along a 3-D path: limbs, tentacles, cables, branches, pipes.
    `radii` is one radius or one per path point (tapered between them). Smoothed, it bends round its points and
    keeps the corners it is given (`corners`, indices of path points): see corner_smooth."""
    pts = corner_smooth(path, samples, corners) if smooth and len(path) >= 3 else [tuple(p) for p in path]
    n = len(pts)
    if isinstance(radii, (int, float)):
        rad = [float(radii)] * n
    else:
        rad = []
        for i in range(n):
            f = i / max(1, n - 1) * (len(radii) - 1)
            k = min(int(f), len(radii) - 2)
            rad.append(radii[k] + (radii[k + 1] - radii[k]) * (f - k))
    frames = _frames(pts)
    circles = []
    for p, (t, nrm, bin_), r in zip(pts, frames, rad):
        circles.append([tuple(p[k] + r * (math.cos(2 * math.pi * s / sides) * nrm[k]
                                          + math.sin(2 * math.pi * s / sides) * bin_[k]) for k in range(3))
                        for s in range(sides)])
    m = Mesh()
    for i, circle in enumerate(circles):
        if i in (0, n - 1):
            m.loop(circle, OUTLINE)
        elif ring_every and i % ring_every == 0:
            m.loop(circle, CONTOUR)
    for s in _every(sides, longitudinal):
        m.loop([circles[i][s] for i in range(n)], OUTLINE, closed=False)
    for i in range(n - 1):
        for s in range(sides):
            q = (s + 1) % sides
            m.quad(circles[i][s], circles[i][q], circles[i + 1][q], circles[i + 1][s])
    if caps:   # each cap turns the other way round its circle from the side it closes
        for s in range(sides):
            q = (s + 1) % sides
            m.tris.append((pts[0], circles[0][q], circles[0][s]))
            m.tris.append((pts[-1], circles[-1][s], circles[-1][q]))
    return _outward(m)


def curve(points, smooth=False, closed=False, samples=8, cls=OUTLINE):
    m = Mesh()
    if smooth and len(points) >= 3:
        src = list(points) + ([points[0], points[1]] if closed else [])
        pts = catmull_rom(src, samples)
        if closed:
            pts = pts[samples:-samples] if len(pts) > 2 * samples else pts
    else:
        pts = [tuple(p) for p in points]
    m.loop(pts, cls, closed=closed)
    return m


def paths(polylines, detail=False):
    """Many open polylines in one part (agent tracks, network edges, measured curves): lines only."""
    m = Mesh()
    cls = DETAIL if detail else OUTLINE
    for pts in polylines:
        m.loop([tuple(p) for p in pts], cls, closed=False)
    return m


def plane(width, height, divisions=0):
    """A flat rectangle facing +Z (an artwork face, a sign, a panel)."""
    hw, hh = width / 2, height / 2
    c = [(-hw, -hh, 0.0), (hw, -hh, 0.0), (hw, hh, 0.0), (-hw, hh, 0.0)]
    m = Mesh()
    m.loop(c)
    m.quad(*c)
    for k in range(1, divisions + 1):
        f = k / (divisions + 1)
        m.line((-hw + width * f, -hh, 0.0), (-hw + width * f, hh, 0.0), DETAIL)
        m.line((-hw, -hh + height * f, 0.0), (hw, -hh + height * f, 0.0), DETAIL)
    return m


def grid(width, depth, divisions):
    """A survey grid on the ground plane (XZ), centred on the origin."""
    m = Mesh()
    hw, hd = width / 2, depth / 2
    for k in range(divisions + 1):
        f = k / divisions
        cls = OUTLINE if k in (0, divisions) else DETAIL
        m.line((-hw + width * f, 0.0, -hd), (-hw + width * f, 0.0, hd), cls)
        m.line((-hw, 0.0, -hd + depth * f), (hw, 0.0, -hd + depth * f), cls)
    return m


def terrain(width, depth, heights, contour=0.0, grid_every=4, skirt=True, index=5):
    """A heightfield: rows run back (-Z, north) to front (+Z), columns west (-X) to east (+X);
    heights in metres above the base (y = 0). Contour lines every `contour` metres (marching
    squares; every `index`-th one a bold index contour), a sparse survey grid (`grid_every` 0:
    none), an edge skirt to the base, and glass triangles for the surface."""
    m = Mesh()
    rows, cols = len(heights), len(heights[0])
    dx, dz = width / (cols - 1), depth / (rows - 1)
    x0, z0 = -width / 2, -depth / 2

    def at(r, c):
        return (x0 + c * dx, heights[r][c], z0 + r * dz)
    for r in range(rows - 1):
        for c in range(cols - 1):
            a, b, d, e = at(r, c), at(r, c + 1), at(r + 1, c + 1), at(r + 1, c)
            m.tris.append((a, d, b))
            m.tris.append((a, e, d))
    step = grid_every
    inner = range(1, rows - 1) if skirt else range(rows)  # the skirt draws the edges
    for r in (r for r in inner if step and r % step == 0):
        for c in range(cols - 1):
            m.line(at(r, c), at(r, c + 1), DETAIL)
    for c in (c for c in (range(1, cols - 1) if skirt else range(cols)) if step and c % step == 0):
        for r in range(rows - 1):
            m.line(at(r, c), at(r + 1, c), DETAIL)
    if skirt:
        edge = [at(0, c) for c in range(cols)] + [at(r, cols - 1) for r in range(1, rows)] + \
               [at(rows - 1, c) for c in range(cols - 2, -1, -1)] + [at(r, 0) for r in range(rows - 2, 0, -1)]
        m.loop(edge, OUTLINE)
        base = [(x0, 0.0, z0), (x0 + width, 0.0, z0), (x0 + width, 0.0, z0 + depth), (x0, 0.0, z0 + depth)]
        m.loop(base, OUTLINE)
        for p in base:
            q = (p[0], 0.0, p[2])
            r_, c_ = (0 if p[2] == z0 else rows - 1), (0 if p[0] == x0 else cols - 1)
            m.line(q, at(r_, c_), CONTOUR)
    if contour and contour > 0:
        lo = min(min(row) for row in heights)
        hi = max(max(row) for row in heights)
        k = int(lo // contour) + 1
        while k * contour < hi:
            level = k * contour
            cls = OUTLINE if k % max(1, index) == 0 else DETAIL  # index contours carry the relief
            for r in range(rows - 1):
                for c in range(cols - 1):
                    corners = [at(r, c), at(r, c + 1), at(r + 1, c + 1), at(r + 1, c)]
                    cuts = []
                    for i in range(4):
                        p1, p2 = corners[i], corners[(i + 1) % 4]
                        if (p1[1] < level) != (p2[1] < level):
                            t = (level - p1[1]) / (p2[1] - p1[1])
                            cuts.append((p1[0] + (p2[0] - p1[0]) * t, level, p1[2] + (p2[2] - p1[2]) * t))
                    for i in range(0, len(cuts) - 1, 2):
                        m.line(cuts[i], cuts[i + 1], cls)
            k += 1
    return m


def globe(radius, paths, graticule=30, faces=True):
    """A globe: lon/lat paths in degrees (coastlines) drawn on a sphere of `radius`, the
    north pole up (+Y) and longitude 0 facing the front (+Z); a graticule every `graticule`
    degrees (0: none), the equator, and glass faces (unless `faces` is false). A segment that crosses the antimeridian
    is not drawn; long segments are divided so they follow the surface."""
    m = Mesh()

    def at(lon, lat, lift=1.0):
        lo, la = math.radians(lon), math.radians(lat)
        r = radius * lift
        return (r * math.cos(la) * math.sin(lo), r * math.sin(la), r * math.cos(la) * math.cos(lo))
    for path in paths:
        for (lo1, la1), (lo2, la2) in zip(path, path[1:]):
            if abs(lo2 - lo1) > 180:
                continue
            k = max(1, int(max(abs(lo2 - lo1), abs(la2 - la1)) / 2.0))
            prev = at(lo1, la1, 1.002)
            for i in range(1, k + 1):
                q = at(lo1 + (lo2 - lo1) * i / k, la1 + (la2 - la1) * i / k, 1.002)
                m.line(prev, q, OUTLINE)
                prev = q
    if graticule:
        for lon in range(-180, 180, graticule):
            m.loop([at(lon, la) for la in range(-90, 91, 3)], DETAIL, closed=False)
        for lat in range(-90 + graticule, 90, graticule):
            m.loop([at(lo, lat) for lo in range(-180, 180, 3)], CONTOUR if lat == 0 else DETAIL)
    if not faces:
        return m
    rows, cols = 18, 36
    grid = [[at(-180 + 360 * j / cols, -90 + 180 * i / rows, 0.995) for j in range(cols)] for i in range(rows + 1)]
    for i in range(rows):
        for j in range(cols):
            k = (j + 1) % cols
            m.quad(grid[i][j], grid[i][k], grid[i + 1][k], grid[i + 1][j])
    return m


def _hash01(seed, i, k):
    x = math.sin(seed * 12.9898 + i * 78.233 + k * 37.719) * 43758.5453
    return x - math.floor(x)


def scatter(count, region, size, seed, shape=3):
    """Deterministic points filling a box [w, h, d] or an ellipsoid shell/volume:
    dust, spores, sparks, stars. `region` is ("box", w, h, d) or ("sphere", r, shell)."""
    m = Mesh()
    for i in range(count):
        u, v, w = _hash01(seed, i, 1), _hash01(seed, i, 2), _hash01(seed, i, 3)
        if region[0] == "box":
            p = ((u - 0.5) * region[1], (v - 0.5) * region[2], (w - 0.5) * region[3])
        else:
            r = region[1] * (1.0 - region[2] * w if region[2] > 0 else w ** (1 / 3))
            th, ph = 2 * math.pi * u, math.acos(2 * v - 1)
            p = (r * math.sin(ph) * math.cos(th), r * math.cos(ph), r * math.sin(ph) * math.sin(th))
        m.points.append((p, shape))
    return m


# ---------------------------------------------------------------------------- explicit meshes

CREASE_DEG = 30.0   # two faces that bend by more than this meet at a drawn crease


def triangle_height(a, b, c):
    """A triangle's smallest height in metres: 0 when its corners coincide or stand in one line."""
    longest = max(math.dist(a, b), math.dist(b, c), math.dist(c, a))
    n = _cross(_sub(b, a), _sub(c, a))
    return math.sqrt(_dot(n, n)) / longest if longest > 0 else 0.0


def mesh(vertices, triangles, edges=None):
    """A surface given point by point: every vertex and triangle exactly as written, never welded, smoothed, filled,
    turned or closed. `edges` names the lines to draw. Without it every edge is drawn once: a rim (an edge of one
    triangle), an edge shared by more than two and a crease as outline, the rest as fine detail."""
    m = Mesh()
    pts = [tuple(float(x) for x in v) for v in vertices]
    m.tris = [(pts[i], pts[j], pts[k]) for i, j, k in triangles]
    if edges is not None:
        for i, j in edges:
            m.line(pts[i], pts[j])
        return m
    faces = {}   # edge -> [(normal, whether the triangle runs it low to high)], in the order the edges first appear
    for t, tri in zip(triangles, m.tris):
        n = _norm(_cross(_sub(tri[1], tri[0]), _sub(tri[2], tri[0])))
        for i, j in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            faces.setdefault((min(i, j), max(i, j)), []).append((n, i < j))
    flat = math.cos(math.radians(CREASE_DEG))
    for (i, j), near in faces.items():
        cls = OUTLINE
        if len(near) == 2:
            (n0, up0), (n1, up1) = near
            bend = _dot(n0, n1) * (1 if up0 != up1 else -1)   # neighbours wound opposite ways: compare them as one side
            cls = DETAIL if bend >= flat else OUTLINE
        m.line(pts[i], pts[j], cls)
    return m
