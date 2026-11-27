"""
The Mage - rigged RPG player character, generated procedurally with Blender (bpy).

Run:  python build_mage.py [--no-render]
Out:  export/mage.glb, export/mage.fbx, export/mage.blend, textures/*.png, renders/*.png

Conventions: metres, Z up, character faces -Y (Blender front view), +X is the
character's left. Rest pose is an A-pose. Height ~1.76 m.
"""
import math
import os
import random
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
EXPORT = os.path.join(HERE, "export")
TEX = os.path.join(HERE, "textures")
RENDERS = os.path.join(HERE, "renders")
for d in (EXPORT, TEX, RENDERS):
    os.makedirs(d, exist_ok=True)

random.seed(7)
V = Vector
FWD, BACK, UP, DOWN = V((0, -1, 0)), V((0, 1, 0)), V((0, 0, 1)), V((0, 0, -1))

# --------------------------------------------------------------------------
# Palette (from the concept sheet)
# --------------------------------------------------------------------------
PAL = {
    "Hair": "#A6A7AE", "HairDark": "#6C6D76", "Skin": "#E2A47B", "SkinDark": "#9C5F45",
    "Scarf": "#69704F", "TunicLight": "#D2B690", "TunicDark": "#3E4948", "Pants": "#4A4135",
    "Leather": "#6F4A2B", "LeatherDark": "#4C321E", "Metal": "#8A8272", "Gold": "#C9A66B",
    "Wood": "#8B6B4A", "Crystal": "#B4F4FF", "EyeWhite": "#F2EEE6", "Iris": "#5B7078",
    "Pupil": "#1C2226",
}


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def lin(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


# --------------------------------------------------------------------------
# Scene / materials / textures
# --------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = 30
coll = scene.collection
MATS = {}


def make_mat(name, rough=0.85, metallic=0.0, emission=0.0, image=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    col = lin(hex_rgb(PAL.get(name, "#FFFFFF"))) + (1,)
    b.inputs["Base Color"].default_value = col
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metallic
    if emission:
        b.inputs["Emission Color"].default_value = col
        b.inputs["Emission Strength"].default_value = emission
    if image is not None:
        t = m.node_tree.nodes.new("ShaderNodeTexImage")
        t.image = image
        t.interpolation = "Closest"
        m.node_tree.links.new(t.outputs["Color"], b.inputs["Base Color"])
    m.diffuse_color = col
    MATS[name] = m
    return m


def save_image(name, arr):
    """arr: (h, w, 3) sRGB floats, row 0 = bottom."""
    h, w, _ = arr.shape
    img = bpy.data.images.new(name, w, h, alpha=False)
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[..., :3] = arr
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = os.path.join(TEX, name + ".png")
    img.file_format = "PNG"
    img.save()
    return img


def cape_texture():
    """Green cloth; the bottom quarter is a tan greek-key trim band."""
    g, t = np.array(hex_rgb(PAL["Scarf"])), np.array(hex_rgb(PAL["Gold"]))
    w = h = 256
    a = np.tile(g, (h, w, 1)).astype(np.float32)
    key = ["XXXXXXX.", "X.......", "X.XXXXX.", "X.X...X.", "X.X.X.X.", "X...X.X.", "XXXXX.X.", "......X."]
    cw, ch = w // 8, 6
    a[2:5] = t
    a[59:62] = t
    for r, row in enumerate(reversed(key)):
        for c, k in enumerate(row):
            if k == "X":
                a[8 + r * ch:8 + (r + 1) * ch, c * cw:(c + 1) * cw] = t
    # subtle cloth shading toward the top
    ramp = np.linspace(0.92, 1.04, h - 64)[:, None, None]
    a[64:] *= ramp
    return save_image("mage_cape", np.clip(a, 0, 1))


def tabard_texture():
    g, t = np.array(hex_rgb(PAL["Scarf"])), np.array(hex_rgb(PAL["Gold"]))
    w, h = 128, 512
    a = np.tile(g * 0.93, (h, w, 1)).astype(np.float32)

    def frame(x0, y0, x1, y1, th):
        a[y0:y1, x0:x1] = t
        a[y0 + th:y1 - th, x0 + th:x1 - th] = g * 0.93

    frame(8, 10, w - 8, h - 10, 5)  # border
    # symbol: two stacked squares joined by a vertical bar
    cx = w // 2
    frame(cx - 26, 250, cx + 26, 302, 7)
    frame(cx - 26, 190, cx + 26, 242, 7)
    a[176:316, cx - 4:cx + 4] = t
    a[316:324, cx - 20:cx + 20] = t
    a[168:176, cx - 20:cx + 20] = t
    return save_image("mage_tabard", np.clip(a, 0, 1))


for n in ("Hair", "HairDark", "Skin", "SkinDark", "Scarf", "TunicLight", "TunicDark", "Pants",
          "EyeWhite", "Iris", "Pupil"):
    make_mat(n)
make_mat("Leather", rough=0.7)
make_mat("LeatherDark", rough=0.7)
make_mat("Wood", rough=0.75)
make_mat("Metal", rough=0.45, metallic=0.9)
make_mat("Gold", rough=0.4, metallic=0.9)
make_mat("Crystal", rough=0.15, emission=2.5)
m = make_mat("SkinFace", rough=0.6)
_ca = m.node_tree.nodes.new("ShaderNodeVertexColor")
_ca.layer_name = "Col"
m.node_tree.links.new(_ca.outputs["Color"], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
MATS["Skin"].node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.6
make_mat("CapeCloth", image=cape_texture())
make_mat("TabardCloth", image=tabard_texture())

# --------------------------------------------------------------------------
# Skeleton definition (rest pose, world space)
# --------------------------------------------------------------------------
ARM_ANGLE = math.radians(55)  # below horizontal
BONES = {}  # name -> (head, tail, parent, deform)


def bone(name, head, tail, parent=None, deform=True):
    BONES[name] = (V(head), V(tail), parent, deform)


def arm_dir(s):
    return V((s * math.cos(ARM_ANGLE), 0, -math.sin(ARM_ANGLE)))


def arm_pt(s, t, y=0.0):
    """Point at distance t along the arm from the shoulder joint."""
    return V((s * 0.175, y, 1.44)) + arm_dir(s) * t


L_UP, L_LOW, L_PALM = 0.27, 0.25, 0.085
T_WRIST = L_UP + L_LOW
FINGERS = [("Index", -0.030, 0.070), ("Middle", -0.010, 0.080), ("Ring", 0.010, 0.074), ("Pinky", 0.029, 0.058)]

bone("Root", (0, 0, 0), (0, 0.25, 0), None, False)
bone("Hips", (0, 0, 0.95), (0, 0, 1.08), "Root")
bone("Spine", (0, 0, 1.08), (0, 0, 1.25), "Hips")
bone("Chest", (0, 0, 1.25), (0, 0, 1.47), "Spine")
bone("Neck", (0, 0, 1.47), (0, 0, 1.57), "Chest")
bone("Head", (0, 0, 1.57), (0, 0, 1.78), "Neck")
bone("Ponytail", (0, 0.105, 1.615), (0, 0.15, 1.47), "Head")
bone("Cape1", (0, 0.19, 1.30), (0, 0.205, 1.06), "Chest")
bone("Cape2", (0, 0.205, 1.06), (0, 0.22, 0.82), "Cape1")
bone("Cape3", (0, 0.22, 0.82), (0, 0.235, 0.58), "Cape2")
for s, sx in ((1, ".L"), (-1, ".R")):
    d = arm_dir(s)
    bone("Shoulder" + sx, (s * 0.03, 0, 1.455), arm_pt(s, 0), "Chest")
    bone("UpperArm" + sx, arm_pt(s, 0), arm_pt(s, L_UP), "Shoulder" + sx)
    bone("LowerArm" + sx, arm_pt(s, L_UP), arm_pt(s, T_WRIST), "UpperArm" + sx)
    bone("Hand" + sx, arm_pt(s, T_WRIST), arm_pt(s, T_WRIST + L_PALM), "LowerArm" + sx)
    for fname, yo, ln in FINGERS:
        k = arm_pt(s, T_WRIST + L_PALM, yo)
        bone(fname + "1" + sx, k, k + d * ln * 0.5, "Hand" + sx)
        bone(fname + "2" + sx, k + d * ln * 0.5, k + d * ln, fname + "1" + sx)
    tb = arm_pt(s, T_WRIST + 0.03, -0.034)
    td = (d * 0.6 + V((0, -0.8, 0))).normalized()
    bone("Thumb1" + sx, tb, tb + td * 0.032, "Hand" + sx)
    bone("Thumb2" + sx, tb + td * 0.032, tb + td * 0.062, "Thumb1" + sx)
    # weapon socket: sits in the palm, points forward along the grip
    wp = arm_pt(s, T_WRIST + 0.05) + V((0, 0, -0.03))
    bone("Weapon" + sx, wp, wp + V((0, -0.1, 0)), "Hand" + sx, False)
    bone("UpperLeg" + sx, (s * 0.09, 0, 0.93), (s * 0.095, -0.012, 0.50), "Hips")
    bone("LowerLeg" + sx, (s * 0.095, -0.012, 0.50), (s * 0.095, 0.005, 0.09), "UpperLeg" + sx)
    bone("Foot" + sx, (s * 0.095, 0.005, 0.09), (s * 0.095, -0.11, 0.025), "LowerLeg" + sx)
    bone("Toes" + sx, (s * 0.095, -0.11, 0.025), (s * 0.095, -0.185, 0.025), "Foot" + sx)

# staff rides on the back; its own bone so it can be re-parented to Weapon.R
STAFF_M = Matrix.Translation((0.31, 0.275, 0.22)) @ Matrix.Rotation(math.radians(-19), 4, "Y")
bone("Staff", STAFF_M @ V((0, 0, 0.75)), STAFF_M @ V((0, 0, 1.05)), "Chest")


# --------------------------------------------------------------------------
# Geometry helpers
# --------------------------------------------------------------------------
def tube(bm, pts, radii, nseg=12, ref=(1, 0, 0), caps=(True, True)):
    """Sweep an elliptical section along a polyline. radii: float or (ru, rv) per point."""
    pts = [V(p) for p in pts]
    refs = [V(r) for r in ref] if isinstance(ref, list) else [V(ref)] * len(pts)
    rings = []
    for i, c in enumerate(pts):
        ref = refs[i]
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        u = ref - t * ref.dot(t)
        if u.length < 1e-4:
            u = t.orthogonal()
        u.normalize()
        v = t.cross(u)
        r = radii[i]
        ru, rv = (r, r) if isinstance(r, (int, float)) else r
        rings.append([bm.verts.new(c + u * ru * math.cos(a) + v * rv * math.sin(a))
                      for a in (2 * math.pi * k / nseg for k in range(nseg))])
    for a, b in zip(rings, rings[1:]):
        for k in range(nseg):
            bm.faces.new((a[k], a[(k + 1) % nseg], b[(k + 1) % nseg], b[k]))
    if caps[0]:
        bm.faces.new(list(reversed(rings[0])))
    if caps[1]:
        bm.faces.new(rings[-1])
    return rings


def box(bm, center, size, rot_z=0.0):
    m = Matrix.Translation(center) @ Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Diagonal((*size, 1))
    bmesh.ops.create_cube(bm, size=1.0, matrix=m)


def ellipsoid(bm, center, radii, nseg=12, nring=7, frame=None):
    """frame: optional 3x3 matrix whose columns are the ellipsoid axes."""
    m = Matrix.Translation(center) @ (frame.to_4x4() if frame else Matrix.Identity(4)) @ Matrix.Diagonal((*radii, 1))
    bmesh.ops.create_uvsphere(bm, u_segments=nseg, v_segments=nring, radius=1.0, matrix=m)


def interp(table, x):
    """Piecewise-linear lookup; table rows are (x, v1, v2, ...)."""
    if x <= table[0][0]:
        return table[0][1:] if len(table[0]) > 2 else table[0][1]
    for a, b in zip(table, table[1:]):
        if x <= b[0]:
            f = (x - a[0]) / (b[0] - a[0])
            out = tuple(a[i] + (b[i] - a[i]) * f for i in range(1, len(a)))
            return out if len(out) > 1 else out[0]
    return table[-1][1:] if len(table[-1]) > 2 else table[-1][1]


def smoothstep(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


TORSO = [(0.98, .155, .105), (1.08, .135, .095), (1.25, .165, .115), (1.40, .172, .112), (1.47, .13, .085), (1.53, .06, .06)]
SKIRT = [(0.66, .215, .155), (0.98, .172, .122), (1.06, .150, .105), (1.10, .14, .1)]


# --------------------------------------------------------------------------
# Skin weights
# --------------------------------------------------------------------------
def seg_dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / ab.length_squared))
    return (p - (a + ab * t)).length


def dist_weights(p, bones, power):
    ds = [(seg_dist(p, BONES[b][0], BONES[b][1]) + 1e-4, b) for b in bones]
    dmin = min(ds)[0]
    w = sorted((((dmin / d) ** power, b) for d, b in ds), reverse=True)[:4]
    w = [(x, b) for x, b in w if x > 0.04]
    tot = sum(x for x, _ in w)
    return {b: x / tot for x, b in w}


def cape_weights(p):
    base = dist_weights(p, ["Chest", "Neck", "Shoulder.L", "Shoulder.R", "UpperArm.L", "UpperArm.R"], 4)
    c = smoothstep((1.36 - p.z) / 0.2) * smoothstep((p.y - 0.02) / 0.1)
    if c <= 0.01:
        return base
    cw = dist_weights(p, ["Cape1", "Cape2", "Cape3"], 3)
    out = {b: w * (1 - c) for b, w in base.items()}
    for b, w in cw.items():
        out[b] = out.get(b, 0) + w * c
    return out


# --------------------------------------------------------------------------
# Part pipeline: bmesh -> object -> (subdiv) -> UVs -> weights; joined per module
# --------------------------------------------------------------------------
MODULES = {}


def activate(ob):
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob


def part(module, name, bm, mat, bones=None, rigid=None, wfn=None, power=5, subdiv=1, solid=0.0, vcol=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    has_uv = len(bm.loops.layers.uv) > 0
    bm.free()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    me.materials.append(MATS[mat])
    if subdiv or solid:
        if subdiv:
            md = ob.modifiers.new("sub", "SUBSURF")
            md.levels = subdiv
        if solid:
            md = ob.modifiers.new("solid", "SOLIDIFY")
            md.thickness = solid
            md.offset = 0.0
            md.use_quality_normals = True
        dg = bpy.context.evaluated_depsgraph_get()
        new = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
        ob.modifiers.clear()
        ob.data = new
        bpy.data.meshes.remove(me)
        me = new
    if has_uv:
        me.uv_layers[0].name = "UVMap"
    else:
        activate(ob)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(island_margin=0.02)
        bpy.ops.object.mode_set(mode="OBJECT")
        me.uv_layers[0].name = "UVMap"
    for p in me.polygons:
        p.use_smooth = True
    if module == "Body":
        ca = me.color_attributes.new("Col", "BYTE_COLOR", "CORNER")
        cols = {v.index: (*(vcol(tuple(v.co)) if vcol else (1, 1, 1)), 1.0) for v in me.vertices}
        for lp in me.loops:
            ca.data[lp.index].color_srgb = cols[lp.vertex_index]
    groups = {}
    for v in me.vertices:
        if rigid:
            w = {rigid: 1.0}
        elif wfn:
            w = wfn(v.co)
        else:
            w = dist_weights(v.co, bones, power)
        for b, x in w.items():
            if b not in groups:
                groups[b] = ob.vertex_groups.new(name=b)
            groups[b].add([v.index], x, "REPLACE")
    MODULES.setdefault(module, []).append(ob)
    return ob


def bvh_of(ob):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    return BVHTree.FromBMesh(bm)


# --------------------------------------------------------------------------
# HEAD
# --------------------------------------------------------------------------
HEAD = {"eye": (0.033, -0.0605, 1.640), "eye_r": 0.0152}


def build_head():
    # ---- sculpt: the head is a signed-distance volume built from smooth-blended forms ----
    def ell(P, c, r):
        q = P - np.array(c)
        r = np.array(r)
        k0 = np.linalg.norm(q / r, axis=1)
        k1 = np.linalg.norm(q / (r * r), axis=1) + 1e-9
        return k0 * (k0 - 1) / k1

    def sph(P, c, r):
        return np.linalg.norm(P - np.array(c), axis=1) - r

    def cap(P, a, b, ra, rb):
        a, b = np.array(a), np.array(b)
        ab = b - a
        t = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
        return np.linalg.norm(P - (a + t[:, None] * ab), axis=1) - (ra + (rb - ra) * t)

    def smin(a, b, k):
        h = np.clip(.5 + .5 * (b - a) / k, 0, 1)
        return b * (1 - h) + a * h - k * h * (1 - h)

    def carve(a, b, k):
        return -smin(-a, b, k)

    EX, EY, EZ = HEAD["eye"]

    def lips(P):
        return np.minimum(ell(P, (0, -.0835, 1.5850), (.0235, .0095, .0060)),
                          ell(P, (0, -.0815, 1.5745), (.0200, .0100, .0068)))

    def eye_open(P, s):
        return ell(P, (s * EX, EY - .014, EZ - .0006), (.0178, .013, .0074))

    def sdf(P):
        d = ell(P, (0, .012, 1.668), (.0765, .095, .089))                      # cranium
        d = smin(d, ell(P, (0, -.018, 1.603), (.0535, .068, .078)), .030)       # face mass
        d = smin(d, ell(P, (0, -.058, 1.586), (.0320, .030, .028)), .020)       # muzzle
        d = smin(d, sph(P, (0, -.067, 1.546), .0165), .020)                     # chin
        d = smin(d, ell(P, (0, -.071, 1.671), (.0500, .014, .0100)), .020)      # brow ridge
        for s in (1, -1):
            d = smin(d, sph(P, (s * .037, .004, 1.588), .0210), .030)           # jaw corner
            d = smin(d, sph(P, (s * .046, -.047, 1.621), .0185), .030)          # cheekbone
            d = carve(d, sph(P, (s * EX, EY - .017, EZ - .001), .0150), .009)   # orbit
            d = smin(d, sph(P, (s * EX, EY, EZ), HEAD["eye_r"] + .0016), .005)  # eyelids
        d = smin(d, cap(P, (0, -.081, 1.652), (0, -.101, 1.614), .0070, .0085), .012)  # nose bridge
        d = smin(d, sph(P, (0, -.105, 1.6075), .0100), .008)                    # nose tip
        for s in (1, -1):
            d = smin(d, sph(P, (s * .0125, -.094, 1.6045), .0075), .007)        # nostril wing
            d = carve(d, sph(P, (s * .0070, -.1005, 1.5975), .0038), .003)      # nostril
            d = carve(d, eye_open(P, s), .0025)                                 # eye opening
        d = smin(d, lips(P), .005)
        d = carve(d, ell(P, (0, -.094, 1.5797), (.0255, .014, .0016)), .003)    # mouth line
        d = carve(d, sph(P, (0, -.094, 1.5935), .0040), .006)                   # philtrum
        return d

    # project a pole-aligned grid (denser on the face) onto the volume
    NL, NV = 84, 60
    C = np.array((0, -.004, 1.625))
    dirs = []
    for j in range(1, NV):
        v = j / NV
        th = math.pi * v + .2 * math.sin(2 * math.pi * v)
        for i in range(NL):
            u = i / NL
            ph = 2 * math.pi * u - .6 * math.sin(2 * math.pi * u)
            dirs.append((math.sin(th) * math.sin(ph), -math.sin(th) * math.cos(ph), math.cos(th)))
    dirs = np.array([(0, 0, 1)] + dirs + [(0, 0, -1)])
    lo, hi = np.zeros(len(dirs)), np.full(len(dirs), .17)
    for _ in range(34):
        mid = (lo + hi) / 2
        inside = sdf(C + dirs * mid[:, None]) < 0
        lo, hi = np.where(inside, mid, lo), np.where(inside, hi, mid)
    pts = C + dirs * ((lo + hi) / 2)[:, None]
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in pts]

    def vid(j, i):
        return vs[1 + (j - 1) * NL + i % NL]

    for i in range(NL):
        bm.faces.new((vs[0], vid(1, i), vid(1, i + 1)))
        bm.faces.new((vs[-1], vid(NV - 1, i + 1), vid(NV - 1, i)))
        for j in range(1, NV - 1):
            bm.faces.new((vid(j, i), vid(j + 1, i), vid(j + 1, i + 1), vid(j, i + 1)))

    # ---- paint: lips, lid line, blush, soft shadow in the orbit ----
    skin, lipc, rim, blush = (np.array(hex_rgb(h)) for h in (PAL["Skin"], "#B86F60", "#5A3328", "#D98A6C"))

    def paint(co):
        P = np.array([co])
        c = skin.copy()
        x, y, z = co
        if y < 0:
            for s in (1, -1):
                b = math.exp(-(((x - s * .046) / .020) ** 2 + ((z - 1.612) / .016) ** 2)) * .35
                c = c * (1 - b) + blush * b
                o = float(np.clip(1 - sph(P, (s * EX, EY - .016, EZ), .0185)[0] / .006, 0, 1)) * .22
                c = c * (1 - o) + rim * o
                e = float(np.clip(1 - eye_open(P, s)[0] / .0014, 0, 1))
                c = c * (1 - e) + rim * e
            m = float(np.clip(1 - lips(P)[0] / .0016, 0, 1))
            c = c * (1 - m * .85) + lipc * m * .85
            if abs(z - 1.5797) < .0013 and abs(x) < .022:
                c = c * .5 + rim * .5
        return c

    head = part("Body", "head", bm, "SkinFace", rigid="Head", subdiv=0, vcol=paint)
    bvh = bvh_of(head)

    def surf(x, z):
        loc, nrm, _, _ = bvh.ray_cast(V((x, -1, z)), V((0, 1, 0)))
        return loc, nrm

    bm = bmesh.new()
    tube(bm, [(0, 0.006, 1.43), (0, 0.006, 1.50), (0, 0.002, 1.585)], [.048, .044, .043], nseg=12)
    part("Body", "neck", bm, "Skin", bones=["Chest", "Neck", "Head"], power=4)

    def line(points, r, mat, name, out=0.001):
        pts = []
        for x, z in points:
            loc, n = surf(x, z)
            pts.append(loc + n * out)
        bm = bmesh.new()
        tube(bm, pts, r, nseg=6, ref=(0, 0, 1))
        part("Body", name, bm, mat, rigid="Head", subdiv=1)

    R = HEAD["eye_r"]
    for s in (1, -1):
        ec = V((s * EX, EY, EZ))
        gaze = V((-s * .02, -1, -.01)).normalized()
        right = UP.cross(gaze).normalized()
        fr = Matrix((right, gaze, gaze.cross(right))).transposed()
        for nm, mat, rad, depth, out, off in (("eye_ball", "EyeWhite", R, R, 0, (0, 0)),
                                              ("eye_iris", "Iris", .0086, .0030, R - .0020, (0, 0)),
                                              ("eye_pupil", "Pupil", .0040, .0022, R - .0008, (0, 0)),
                                              ("eye_glint", "EyeWhite", .0017, .0012, R + .0006, (-.0034, .0038))):
            bm = bmesh.new()
            ellipsoid(bm, ec + gaze * out + right * off[0] + UP * off[1], (rad, depth, rad), nseg=14, nring=8, frame=fr)
            part("Body", nm, bm, mat, rigid="Head", subdiv=0)
        # upper lash line follows the lid edge
        arc = [(s * EX + .0188 * math.cos(a) * s, EZ + .0082 * math.sin(a))
               for a in (math.radians(g) for g in (4, 30, 60, 95, 130, 160, 178))]
        line(arc, [(.0008, .0008), (.0012, .0016), (.0013, .002), (.0013, .0022), (.0013, .002), (.0012, .0016), (.0008, .0008)],
             "Pupil", "eye_lash", out=.0008)
        x = s * EX
        line([(x - s * .020, EZ + .0165), (x - s * .010, EZ + .0205), (x + s * .004, EZ + .0220), (x + s * .023, EZ + .0185)],
             [(.0018, .0036), (.0018, .0046), (.0016, .0040), (.0010, .0014)], "HairDark", "brow", out=.0006)
        # elf ear with a rolled rim
        bm = bmesh.new()
        tube(bm, [(s * .066, .014, 1.632), (s * .096, .024, 1.642), (s * .134, .044, 1.664), (s * .172, .066, 1.692)],
             [(.027, .011), (.024, .0085), (.015, .0055), (.003, .002)], nseg=8, ref=(0, 0, 1))
        part("Body", "ear", bm, "Skin", rigid="Head")
        bm = bmesh.new()
        tube(bm, [(s * .074, .008, 1.628), (s * .100, .017, 1.640), (s * .128, .033, 1.657)],
             [(.014, .004), (.012, .004), (.006, .002)], nseg=6, ref=(0, 0, 1))
        part("Body", "ear_inner", bm, "SkinDark", rigid="Head")
        bm = bmesh.new()
        box(bm, (s * .086, .016, 1.586), (.007, .014, .032))
        tube(bm, [(s * .086, .016, 1.602), (s * .086, .016, 1.614)], [.003, .003], nseg=5)
        part("Body", "earring", bm, "Gold", rigid="Head", subdiv=0)
    line([(-.050, EZ - .016), (-.042, EZ - .034)], [.0009, .0009], "SkinDark", "scar", out=.0004)


# --------------------------------------------------------------------------
# HAIR
# --------------------------------------------------------------------------
def build_hair():
    """Anime-style hair: tapered, flattened clumps that radiate from a crown whorl,
    hug the scalp and flick out at the tips (the curve + bevel + taper technique)."""
    C, R = V((0, .014, 1.680)), V((.089, .103, .097))
    bm = bmesh.new()
    ellipsoid(bm, C, R, nseg=14, nring=9)
    part("Hair", "hair_cap", bm, "Hair", rigid="Head", subdiv=1)

    pole = V((0, .42, 1)).normalized()          # crown sits toward the back of the top
    front = (FWD - pole * FWD.dot(pole)).normalized()
    side = front.cross(pole)                     # +X side

    def scalp(th, al, lift):
        d = pole * math.cos(th) + (front * math.cos(al) + side * math.sin(al)) * math.sin(th)
        return C + V((R.x * d.x, R.y * d.y, R.z * d.z)) * (1 + lift), d

    ZEND = [(0, 1.684), (38, 1.672), (62, 1.628), (100, 1.585), (140, 1.565), (180, 1.548)]

    def clump(al, width, lift, zshift=0.0, flick=.018, swirl=.0, name="hair_clump"):
        a_deg = abs(math.degrees((al + math.pi) % (2 * math.pi) - math.pi))
        zend = interp(ZEND, a_deg) + zshift
        th_end = math.radians(20)
        while th_end < math.radians(150) and scalp(th_end, al, lift)[0].z > zend:
            th_end += math.radians(2)
        n = 9
        pts, radii, refs = [], [], []
        for i in range(n):
            t = i / (n - 1)
            th = math.radians(5) + (th_end - math.radians(5)) * t
            a = al + swirl * t
            p, nrm = scalp(th, a, lift + .02 * math.sin(math.pi * min(t * 1.6, 1)) * .5)
            k = max(0.0, (t - .6) / .4) ** 2
            p = p + nrm * flick * k + DOWN * .006 * k
            w = width * min(1, .35 + t * 4) * (1 - max(0, (t - .5) / .5) ** 1.7) + .0008
            pts.append(p)
            radii.append((w, max(.0008, w * .42)))
            refs.append(nrm)
        refs = [(pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).cross(refs[i]) for i in range(n)]
        bm = bmesh.new()
        tube(bm, pts, radii, nseg=6, ref=refs)
        part("Hair", name, bm, "Hair", rigid="Head", subdiv=0)

    # under layer: broad clumps all the way round
    n1 = 15
    for k in range(n1):
        al = 2 * math.pi * (k + .5) / n1
        clump(al + random.uniform(-.06, .06), random.uniform(.032, .038), .03,
              zshift=random.uniform(-.012, .012), flick=random.uniform(.010, .022), swirl=random.uniform(-.1, .1))
    # top layer: narrower, shorter, lifted, more flick -> spiky silhouette
    n2 = 17
    for k in range(n2):
        al = 2 * math.pi * k / n2 + random.uniform(-.08, .08)
        clump(al, random.uniform(.024, .030), .085, zshift=random.uniform(.015, .05),
              flick=random.uniform(.022, .042), swirl=random.uniform(-.22, .22))
    # fringe: a parting slightly left of centre, longer strands between and beside the eyes
    for deg, w, zs, sw in ((-30, .022, -.022, -.10), (-16, .020, .004, -.16), (-4, .017, -.016, -.10),
                           (9, .018, .010, .14), (22, .021, -.012, .12), (34, .020, -.030, .06)):
        clump(math.radians(deg), w * 1.15, .11, zshift=zs, flick=.004, swirl=sw, name="hair_fringe")
    for s in (1, -1):  # side locks in front of the ears
        clump(math.radians(s * 58), .022, .10, zshift=-.045, flick=.004, swirl=-s * .10, name="hair_sidelock")
    # unruly short clumps lifting off around the crown
    for al, zs in ((.5, .075), (2.0, .07), (3.3, .08), (4.4, .07), (5.6, .075)):
        clump(al, .022, .11, zshift=zs, flick=.05, swirl=.3, name="hair_tuft")
    # ponytail + tie
    bm = bmesh.new()
    tube(bm, [(0, .095, 1.625), (0, .125, 1.60), (0, .142, 1.55), (0, .152, 1.49), (0, .15, 1.44)],
         [.022, .024, .028, .02, .004], nseg=8)
    part("Hair", "ponytail", bm, "Hair", bones=["Head", "Ponytail"], power=3)
    bm = bmesh.new()
    tube(bm, [(0, .118, 1.612), (0, .130, 1.592)], [.027, .027], nseg=8)
    part("Hair", "hair_tie", bm, "Leather", rigid="Head", subdiv=0)


# --------------------------------------------------------------------------
# TUNIC (shirt, sleeves, skirt, tabard)
# --------------------------------------------------------------------------
def build_tunic():
    bm = bmesh.new()
    zs = [1.02, 1.08, 1.16, 1.25, 1.34, 1.40, 1.46, 1.50, 1.525]
    tube(bm, [(0, 0, z) for z in zs], [interp(TORSO, z) for z in zs], nseg=16)
    part("Tunic", "shirt", bm, "TunicLight", bones=["Hips", "Spine", "Chest", "Neck", "Shoulder.L", "Shoulder.R"], power=3)
    for s, sx in ((1, ".L"), (-1, ".R")):
        bm = bmesh.new()
        ts = [-.035, .05, .15, .27, .36, .425, .445]
        tube(bm, [arm_pt(s, t) for t in ts], [.060, .073, .071, .066, .071, .058, .040], nseg=12, ref=(0, 1, 0))
        part("Tunic", "sleeve", bm, "TunicLight", bones=["Shoulder" + sx, "UpperArm" + sx, "LowerArm" + sx], power=6)
    # dark skirt
    bm = bmesh.new()
    zs = [1.085, 1.06, 0.98, 0.88, 0.77, 0.66]
    tube(bm, [(0, 0, z) for z in zs], [interp(SKIRT, z) for z in zs], nseg=18, caps=(True, False))
    part("Tunic", "skirt", bm, "TunicDark", bones=["Hips", "Spine", "UpperLeg.L", "UpperLeg.R"], power=3, solid=.006)
    # front tabard with the emblem
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    nx, nz, top, bot, hw = 4, 9, 1.05, 0.50, 0.068
    grid = []
    for j in range(nz + 1):
        f = j / nz
        z = top + (bot - top) * f
        ry = interp(SKIRT, z)[1]
        row = []
        for i in range(nx + 1):
            u = i / nx
            x = (u - .5) * 2 * hw
            zz = z - (.035 * (1 - abs(u - .5) * 2) if j == nz else 0)  # pointed hem
            row.append((bm.verts.new((x, -(ry + .022) + x * x * 2.2, zz)), (u, 1 - f)))
        grid.append(row)
    for j in range(nz):
        for i in range(nx):
            q = (grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i])
            f = bm.faces.new([v for v, _ in q])
            for lp, (_, c) in zip(f.loops, q):
                lp[uv].uv = c
    part("Tunic", "tabard", bm, "TabardCloth", bones=["Hips", "UpperLeg.L", "UpperLeg.R"], power=2, solid=.006)


# --------------------------------------------------------------------------
# PANTS / BOOTS
# --------------------------------------------------------------------------
def build_legs():
    bm = bmesh.new()
    tube(bm, [(0, 0, 1.06), (0, 0, 0.98), (0, 0, 0.90), (0, 0, 0.845)], [(.14, .098), (.158, .108), (.16, .11), (.10, .08)], nseg=14)
    part("Pants", "pelvis", bm, "Pants", bones=["Hips", "UpperLeg.L", "UpperLeg.R"], power=3)
    for s, sx in ((1, ".L"), (-1, ".R")):
        x = s * .095
        bm = bmesh.new()
        tube(bm, [(s * .088, 0, .96), (s * .092, -.004, .80), (x, -.01, .62), (x, -.012, .49), (x, -.006, .41),
                  (x, -.002, .35), (x, 0, .31)], [.082, .092, .086, .080, .086, .072, .052], nseg=12)
        part("Pants", "pant_leg", bm, "Pants", bones=["Hips", "UpperLeg" + sx, "LowerLeg" + sx], power=6)
        lb = ["LowerLeg" + sx, "Foot" + sx, "Toes" + sx]
        bm = bmesh.new()
        tube(bm, [(x, 0, .335), (x, .002, .25), (x, .004, .16), (x, .005, .085), (x, .008, .03)],
             [.062, .056, .052, .049, .046], nseg=12)
        part("Boots", "boot_shaft", bm, "Leather", bones=lb, power=6)
        bm = bmesh.new()
        tube(bm, [(x, .062, .042), (x, .03, .056), (x, -.03, .053), (x, -.095, .041), (x, -.15, .033), (x, -.182, .026)],
             [(.034, .034), (.046, .052), (.049, .048), (.052, .036), (.047, .029), (.030, .018)], nseg=12)
        part("Boots", "boot_foot", bm, "Leather", bones=lb, power=6)
        bm = bmesh.new()  # sole
        tube(bm, [(x, .066, .009), (x, .02, .009), (x, -.09, .009), (x, -.188, .009)],
             [(.034, .009), (.047, .009), (.054, .009), (.032, .009)], nseg=10)
        part("Boots", "boot_sole", bm, "LeatherDark", bones=lb, power=6)
        bm = bmesh.new()  # folded cuff
        tube(bm, [(x, 0, .30), (x, 0, .31), (x, 0, .355), (x, 0, .365)], [.060, .074, .077, .062], nseg=12)
        part("Boots", "boot_cuff", bm, "Leather", rigid="LowerLeg" + sx)
        bm = bmesh.new()  # ankle strap + buckle
        tube(bm, [(x, .005, .125), (x, .005, .155)], [.056, .055], nseg=12)
        part("Boots", "boot_strap", bm, "LeatherDark", bones=lb, power=6, subdiv=0)
        bm = bmesh.new()
        box(bm, (x + s * .056, .005, .14), (.008, .026, .026))
        part("Boots", "boot_buckle", bm, "Metal", rigid="LowerLeg" + sx, subdiv=0)


# --------------------------------------------------------------------------
# GLOVES / HANDS
# --------------------------------------------------------------------------
def build_hands():
    for s, sx in ((1, ".L"), (-1, ".R")):
        d = arm_dir(s)
        bm = bmesh.new()
        ts = [.395, .405, .50, .525, .535]
        tube(bm, [arm_pt(s, t) for t in ts], [.050, .057, .048, .046, .038], nseg=12, ref=(0, 1, 0))
        part("Gloves", "bracer", bm, "Leather", bones=["LowerArm" + sx, "Hand" + sx], power=6)
        for t in (.425, .485):
            bm = bmesh.new()
            r = .0575 - (t - .405) * .09
            tube(bm, [arm_pt(s, t - .008), arm_pt(s, t + .008)], [r, r - .001], nseg=12, ref=(0, 1, 0))
            part("Gloves", "bracer_strap", bm, "LeatherDark", rigid="LowerArm" + sx, subdiv=0)
        bm = bmesh.new()
        tube(bm, [arm_pt(s, T_WRIST - .012), arm_pt(s, T_WRIST + .03), arm_pt(s, T_WRIST + L_PALM + .004)],
             [(.030, .021), (.041, .018), (.041, .014)], nseg=10, ref=(0, 1, 0))
        part("Gloves", "glove", bm, "Leather", bones=["LowerArm" + sx, "Hand" + sx], power=6)
        for fname, yo, ln in FINGERS:
            k = arm_pt(s, T_WRIST + L_PALM - .006, yo)
            bm = bmesh.new()
            tube(bm, [k, k + d * ln * .5, k + d * (ln + .004)], [.0098, .0092, .0068], nseg=6, ref=(0, 1, 0))
            part("Body", "finger", bm, "Skin", bones=["Hand" + sx, fname + "1" + sx, fname + "2" + sx], power=6)
        h, t, _, _ = BONES["Thumb1" + sx]
        t2 = BONES["Thumb2" + sx][1]
        bm = bmesh.new()
        tube(bm, [h - (t - h) * .4, t, t2 + (t2 - t) * .1], [.0125, .011, .008], nseg=6, ref=(0, 0, 1))
        part("Body", "thumb", bm, "Skin", bones=["Hand" + sx, "Thumb1" + sx, "Thumb2" + sx], power=6)


# --------------------------------------------------------------------------
# BELTS / POUCHES / CHEST STRAPS
# --------------------------------------------------------------------------
def build_belts():
    def ring(zs, offs, table):
        bm = bmesh.new()
        tube(bm, [(0, 0, z) for z in zs], [tuple(r + o for r in interp(table, z)) for z, o in zip(zs, offs)],
             nseg=20, caps=(False, False))
        return bm

    part("Belts", "belt", ring([1.012, 1.018, 1.072, 1.078], [.004, .014, .014, .004], SKIRT), "Leather",
         bones=["Hips", "Spine"], power=3, subdiv=0)
    ry = interp(SKIRT, 1.045)[1]
    bm = bmesh.new()
    box(bm, (0, -(ry + .018), 1.045), (.062, .012, .066))
    part("Belts", "buckle", bm, "Metal", rigid="Hips", subdiv=0)
    bm = bmesh.new()
    box(bm, (0, -(ry + .022), 1.045), (.036, .012, .040))
    part("Belts", "buckle_inner", bm, "Leather", rigid="Hips", subdiv=0)
    # pouches
    for th, sz, zc in ((52, (.085, .042, .095), .985), (-52, (.085, .042, .095), .985), (118, (.065, .038, .075), .99)):
        a = math.radians(th)
        rx, ry2 = interp(SKIRT, zc)
        c = V(((rx + .028) * math.sin(a), -(ry2 + .028) * math.cos(a), zc))
        rz = math.atan2(c.x * ry2 / rx, -c.y * rx / ry2)
        bm = bmesh.new()
        box(bm, c, sz, rz)
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=.008, segments=1, affect="EDGES")
        part("Belts", "pouch", bm, "Leather", rigid="Hips", subdiv=0)
        out = V((math.sin(rz), -math.cos(rz), 0))
        bm = bmesh.new()
        box(bm, c + out * .006 + V((0, 0, sz[2] * .22)), (sz[0] + .008, sz[1] + .006, sz[2] * .56), rz)
        bmesh.ops.bevel(bm, geom=bm.edges[:], offset=.006, segments=1, affect="EDGES")
        part("Belts", "pouch_flap", bm, "LeatherDark", rigid="Hips", subdiv=0)
        bm = bmesh.new()
        box(bm, c + out * (sz[1] * .5 + .012) + V((0, 0, -.004)), (.016, .008, .02), rz)
        part("Belts", "pouch_clasp", bm, "Metal", rigid="Hips", subdiv=0)
    # crossed chest straps: two tilted loops around the torso
    for sg in (1, -1):
        bm = bmesh.new()
        n = 28
        lo, hi = [], []
        for k in range(n):
            a = 2 * math.pi * k / n
            z = 1.25 + .16 * math.sin(a) * sg
            for lst, dz in ((lo, -.017), (hi, .017)):
                rx, ry2 = interp(TORSO, z + dz)
                lst.append(bm.verts.new(((rx + .011) * math.sin(a), -(ry2 + .011) * math.cos(a), z + dz)))
        for k in range(n):
            bm.faces.new((lo[k], lo[(k + 1) % n], hi[(k + 1) % n], hi[k]))
        part("Belts", "chest_strap", bm, "Leather", bones=["Spine", "Chest"], power=3, subdiv=0, solid=.007)
    bm = bmesh.new()
    box(bm, (0, -(interp(TORSO, 1.25)[1] + .02), 1.25), (.04, .012, .04))
    part("Belts", "strap_ring", bm, "Metal", rigid="Chest", subdiv=0)


# --------------------------------------------------------------------------
# SCARF / CAPE (mantle with trim, cowl, hood)
# --------------------------------------------------------------------------
def build_cape():
    RX = [(0, .078), (.02, .16), (.05, .235), (.10, .278), (.17, .328), (.24, .348), (.42, .31), (.95, .285)]
    RYF = [(0, .078), (.03, .108), (.08, .138), (.15, .152), (.35, .16)]
    RYB = [(0, .082), (.03, .125), (.08, .16), (.2, .185), (.5, .205), (.95, .24)]
    ztop, band, na, reps = 1.535, .09, 36, 24

    def hem_z(phi):
        t = phi / math.pi
        if t < .45:
            return 1.185 + (1.30 - 1.185) * (t / .45) ** .85
        if t < .58:
            return 1.30
        return 1.30 - (1.30 - .60) * smoothstep((t - .58) / .42) ** .85

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    fr = [0, .07, .17, .29, .42, .56, .70, .84, 1.0]
    cols = []
    for j in range(na):
        th = 2 * math.pi * j / na
        phi = th if th <= math.pi else 2 * math.pi - th
        sh = ztop - hem_z(phi)
        ss = [f * (sh - band) for f in fr] + [sh - .07, sh - .02, sh]
        wb = (1 - math.cos(phi)) / 2
        col = []
        for s_ in ss:
            rx = interp(RX, s_)
            ry = interp(RYF, s_) * (1 - wb) + interp(RYB, s_) * wb
            h = sh - s_
            v = .25 * h / band if h <= band else .25 + .75 * (h - band) / (sh - band)
            col.append((bm.verts.new((rx * math.sin(th), -ry * math.cos(th), ztop - s_)), v))
        cols.append(col)
    for j in range(na):
        a, b = cols[j], cols[(j + 1) % na]
        u0, u1 = j / na * reps, (j + 1) / na * reps
        for i in range(len(a) - 1):
            f = bm.faces.new((a[i][0], b[i][0], b[i + 1][0], a[i + 1][0]))
            for lp, c in zip(f.loops, ((u0, a[i][1]), (u1, b[i][1]), (u1, b[i + 1][1]), (u0, a[i + 1][1]))):
                lp[uv].uv = c
    part("Cape", "mantle", bm, "CapeCloth", wfn=cape_weights, solid=.007)
    # cowl: thick folded collar, sagging toward the chest
    bm = bmesh.new()
    n = 16
    loop = []
    for k in range(n + 1):
        a = 2 * math.pi * k / n
        loop.append(V((.098 * math.sin(a), .012 - .108 * math.cos(a), 1.497 - .034 * math.cos(a))))
    bm2 = bmesh.new()
    for bmx, sc, dz in ((bm, 1.0, 0.0), (bm2, 1.16, -.038)):
        pts = [V((p.x * sc, p.y * sc, p.z + dz)) for p in loop[:-1]]
        ringv = []
        for i, c in enumerate(pts):
            t = (pts[(i + 1) % n] - pts[i - 1]).normalized()
            u = UP - t * UP.dot(t)
            u.normalize()
            w = t.cross(u)
            ringv.append([bmx.verts.new(c + u * .034 * math.cos(q) + w * .04 * math.sin(q))
                          for q in (2 * math.pi * m / 8 for m in range(8))])
        for i in range(n):
            a_, b_ = ringv[i], ringv[(i + 1) % n]
            for m in range(8):
                bmx.faces.new((a_[m], a_[(m + 1) % 8], b_[(m + 1) % 8], b_[m]))
    part("Cape", "cowl", bm, "Scarf", bones=["Chest", "Neck"], power=3)
    part("Cape", "cowl_lower", bm2, "Scarf", bones=["Chest", "Neck", "Shoulder.L", "Shoulder.R"], power=3)
    # hood resting on the back
    bm = bmesh.new()
    tube(bm, [(0, .10, 1.545), (0, .15, 1.50), (0, .185, 1.42), (0, .20, 1.33), (0, .205, 1.265)],
         [(.085, .05), (.13, .07), (.125, .066), (.085, .045), (.012, .008)], nseg=12, ref=(1, 0, 0))
    part("Cape", "hood", bm, "Scarf", bones=["Chest", "Neck", "Cape1"], power=3)


# --------------------------------------------------------------------------
# STAFF
# --------------------------------------------------------------------------
def build_staff():
    def sp(name, bm, mat, subdiv=0):
        bmesh.ops.transform(bm, matrix=STAFF_M, verts=bm.verts[:])
        part("Staff", name, bm, mat, rigid="Staff", subdiv=subdiv)

    bm = bmesh.new()
    tube(bm, [(0, 0, z) for z in (0, .3, .7, 1.1, 1.43)], [.015, .017, .0165, .017, .018], nseg=8)
    sp("staff_shaft", bm, "Wood")
    bm = bmesh.new()
    tube(bm, [(0, 0, -.07), (0, 0, -.01), (0, 0, .03)], [.002, .017, .019], nseg=8)
    for z in (.32, 1.12, 1.40):
        tube(bm, [(0, 0, z - .012), (0, 0, z + .012)], [.0225, .0225], nseg=8)
    tube(bm, [(0, 0, 1.415), (0, 0, 1.445), (0, 0, 1.47)], [.026, .032, .02], nseg=8)
    tube(bm, [(0, 0, 1.755), (0, 0, 1.775), (0, 0, 1.84)], [.02, .017, .002], nseg=8)
    sp("staff_fittings", bm, "Metal")
    bm = bmesh.new()
    for z0 in (.72, .76, .80, .84, .88):
        tube(bm, [(0, 0, z0), (0, 0, z0 + .034)], [.0205, .0205], nseg=8)
    sp("staff_grip", bm, "Leather")
    bm = bmesh.new()  # cage prongs around the crystal
    prof = [(.018, 1.455), (.05, 1.50), (.072, 1.575), (.066, 1.65), (.04, 1.715), (.014, 1.765)]
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        ca, sa = math.cos(a), math.sin(a)
        tube(bm, [(r * ca, r * sa, z) for r, z in prof], [(.011, .007)] * len(prof), nseg=6, ref=(-sa, ca, 0))
    sp("staff_cage", bm, "Metal", subdiv=1)
    bm = bmesh.new()
    tube(bm, [(0, 0, 1.495), (0, 0, 1.59), (0, 0, 1.72)], [.0015, .043, .0015], nseg=6)
    sp("staff_crystal", bm, "Crystal")


# --------------------------------------------------------------------------
# Assemble
# --------------------------------------------------------------------------
build_head()
build_hair()
build_tunic()
build_legs()
build_hands()
build_belts()
build_cape()
build_staff()

arm_data = bpy.data.armatures.new("MageRig")
rig = bpy.data.objects.new("Mage", arm_data)
coll.objects.link(rig)
activate(rig)
bpy.ops.object.mode_set(mode="EDIT")
for name, (h, t, parent, deform) in BONES.items():
    eb = arm_data.edit_bones.new(name)
    eb.head, eb.tail = h, t
    eb.use_deform = deform
    if parent:
        eb.parent = arm_data.edit_bones[parent]
        eb.use_connect = (arm_data.edit_bones[parent].tail - h).length < 1e-5
bpy.ops.object.mode_set(mode="OBJECT")
arm_data.display_type = "STICK"
rig.show_in_front = True

MESHES = {}
tris = 0
for module, obs in MODULES.items():
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    if len(obs) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = ob.data.name = "Mage_" + module
    ob.data.set_sharp_from_angle(angle=math.radians(50))
    ob.parent = rig
    ob.modifiers.new("Armature", "ARMATURE").object = rig
    MESHES[module] = ob
    n = sum(len(p.vertices) - 2 for p in ob.data.polygons)
    tris += n
    print(f"  {ob.name:14s} {n:6d} tris, {len(ob.data.materials)} materials")
print(f"TOTAL {tris} tris, {len(BONES)} bones")

# --------------------------------------------------------------------------
# Animations (FK). Rotations are expressed in rest-pose world axes.
# --------------------------------------------------------------------------
REST3 = {b.name: b.matrix_local.to_3x3() for b in arm_data.bones}


def bdir(b):
    return (BONES[b][1] - BONES[b][0]).normalized()


def T(b, target, deg):
    """Swing bone b toward a world direction by deg."""
    return (bdir(b).cross(V(target).normalized()).normalized(), deg)


def X(deg):
    return (V((1, 0, 0)), deg)  # + leans / nods forward


def Z(deg):
    return (V((0, 0, 1)), deg)


def relaxed():
    p = {}
    for sx in (".L", ".R"):
        p["UpperArm" + sx] = [T("UpperArm" + sx, DOWN, 20)]
        p["LowerArm" + sx] = [T("LowerArm" + sx, FWD, 14)]
        for f in ("Index", "Middle", "Ring", "Pinky"):
            p[f + "1" + sx] = [T(f + "1" + sx, DOWN, 18)]
            p[f + "2" + sx] = [T(f + "2" + sx, DOWN, 22)]
    return p


def merge(*poses):
    out = {}
    for p in poses:
        for k, v in p.items():
            if k == "_loc":
                out[k] = v
            else:
                out[k] = out.get(k, []) + v
    return out


def apply_pose(pose, frame=None):
    for pb in rig.pose.bones:
        q = Quaternion()
        inv = REST3[pb.name].inverted()
        for axis, deg in pose.get(pb.name, []):
            q = Quaternion(inv @ axis, math.radians(deg)) @ q
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = q
        pb.location = (0, 0, 0)
        if pb.name == "Hips" and "_loc" in pose:
            pb.location = REST3["Hips"].inverted() @ V(pose["_loc"])
        if frame is not None:
            pb.keyframe_insert("rotation_quaternion", frame=frame)
            if pb.name == "Hips":
                pb.keyframe_insert("location", frame=frame)


ACTIONS = {}


def make_action(name, keys):
    rig.animation_data_create()
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data.action = act
    for frame, pose in keys:
        apply_pose(pose, frame)
    ACTIONS[name] = (act, keys[0][0], keys[-1][0])
    rig.animation_data.action = None
    apply_pose({})


def stride(lead, amp, lean):
    """Contact pose with `lead` leg forward."""
    a, b = ("L", "R") if lead == "L" else ("R", "L")
    sg = 1 if lead == "L" else -1
    return merge(relaxed(), {
        "UpperLeg." + a: [T("UpperLeg." + a, FWD, 26 * amp)], "LowerLeg." + a: [T("LowerLeg." + a, BACK, 8 * amp)],
        "Foot." + a: [T("Foot." + a, UP, 12)],
        "UpperLeg." + b: [T("UpperLeg." + b, BACK, 20 * amp)], "LowerLeg." + b: [T("LowerLeg." + b, BACK, 22 * amp)],
        "Foot." + b: [T("Foot." + b, DOWN, 18)],
        "UpperArm." + b: [T("UpperArm." + b, FWD, 22 * amp)], "LowerArm." + b: [T("LowerArm." + b, FWD, 18 * amp)],
        "UpperArm." + a: [T("UpperArm." + a, BACK, 20 * amp)],
        "Chest": [Z(-6 * sg * amp), X(lean * .5)], "Hips": [Z(4 * sg * amp)], "Spine": [X(lean * .5)],
        "Head": [X(-lean * .6)],
        "Cape1": [X(-6 * amp)], "Cape2": [X(-8 * amp), Z(3 * sg)], "Cape3": [X(-8 * amp), Z(5 * sg)],
        "Ponytail": [X(-8 * amp)],
        "_loc": (0, 0, -.022 * amp),
    })


def passing(support, amp, lean):
    a, b = ("L", "R") if support == "L" else ("R", "L")
    return merge(relaxed(), {
        "UpperLeg." + a: [T("UpperLeg." + a, FWD, 3)], "LowerLeg." + a: [T("LowerLeg." + a, BACK, 5)],
        "UpperLeg." + b: [T("UpperLeg." + b, FWD, 24 * amp)], "LowerLeg." + b: [T("LowerLeg." + b, BACK, 58 * amp)],
        "Chest": [X(lean * .5)], "Spine": [X(lean * .5)], "Head": [X(-lean * .6)],
        "Cape1": [X(-4 * amp)], "Cape2": [X(-12 * amp)], "Cape3": [X(-12 * amp)], "Ponytail": [X(-12 * amp)],
        "_loc": (0, 0, .012 * amp),
    })


def build_actions():
    base = relaxed()
    breathe = merge(base, {
        "Chest": [X(-2)], "Spine": [X(-1)], "Head": [X(2)],
        "Shoulder.L": [T("Shoulder.L", UP, 4)], "Shoulder.R": [T("Shoulder.R", UP, 4)],
        "UpperArm.L": [T("UpperArm.L", DOWN, 3)], "UpperArm.R": [T("UpperArm.R", DOWN, 3)],
        "Cape2": [X(-2)], "Cape3": [X(-3)], "Ponytail": [X(-3)], "_loc": (0, 0, .004),
    })
    make_action("Idle", [(0, base), (30, breathe), (60, base)])
    make_action("Walk", [(0, stride("L", 1, 3)), (8, passing("L", 1, 3)), (16, stride("R", 1, 3)),
                         (24, passing("R", 1, 3)), (32, stride("L", 1, 3))])
    make_action("Run", [(0, stride("L", 1.6, 14)), (5, passing("L", 1.5, 14)), (10, stride("R", 1.6, 14)),
                        (15, passing("R", 1.5, 14)), (20, stride("L", 1.6, 14))])
    wind = merge(base, {
        "Spine": [Z(10)], "Chest": [Z(10), X(-3)], "Head": [Z(-14)],
        "UpperArm.R": [T("UpperArm.R", (0, .6, -.3), 30)], "LowerArm.R": [T("LowerArm.R", FWD, 55)],
        "UpperArm.L": [T("UpperArm.L", FWD, 20)], "Cape2": [Z(-5)], "Cape3": [Z(-8)],
    })
    fingers_open = {}
    for f in ("Index", "Middle", "Ring", "Pinky"):
        fingers_open[f + "1.R"] = [T(f + "1.R", UP, 34)]
        fingers_open[f + "2.R"] = [T(f + "2.R", UP, 30)]
    cast = merge(base, fingers_open, {
        "Spine": [Z(-8), X(4)], "Chest": [Z(-10), X(4)], "Head": [Z(12), X(-3)],
        "Shoulder.R": [T("Shoulder.R", FWD, 12)],
        "UpperArm.R": [T("UpperArm.R", (0, -1, .45), 96)], "LowerArm.R": [T("LowerArm.R", UP, 8)],
        "Hand.R": [T("Hand.R", UP, 25)],
        "UpperArm.L": [T("UpperArm.L", (.4, .6, -.3), 22)], "LowerArm.L": [T("LowerArm.L", FWD, 30)],
        "Cape1": [X(-8)], "Cape2": [X(-14), Z(6)], "Cape3": [X(-16), Z(10)], "Ponytail": [X(-18)],
    })
    make_action("Cast", [(0, base), (10, wind), (17, cast), (30, cast), (45, base)])


build_actions()
scene.frame_start, scene.frame_end = 0, 60


def preview(name, frame):
    act = ACTIONS[name][0]
    ad = rig.animation_data
    ad.action = act
    if getattr(ad, "action_slot", None) is None and getattr(act, "slots", None):
        ad.action_slot = act.slots[0]
    scene.frame_set(frame)


# --------------------------------------------------------------------------
# Renders
# --------------------------------------------------------------------------
def render_all():
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 40
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 900, 1200
    scene.view_settings.view_transform = "Standard"
    world = bpy.data.worlds.new("World")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (.07, .09, .11, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 1.6
    scene.world = world
    for nm, rot, en in (("Key", (50, 0, -35), 3.2), ("Fill", (60, 0, 150), 1.4)):
        l = bpy.data.lights.new(nm, "SUN")
        l.energy = en
        o = bpy.data.objects.new(nm, l)
        o.rotation_euler = [math.radians(a) for a in rot]
        coll.objects.link(o)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    cam.data.type = "ORTHO"
    coll.objects.link(cam)
    scene.camera = cam
    rig.hide_render = True

    def shot(fn, pos, target=(0, 0, .93), scale=2.05, res=(900, 1200)):
        cam.location = pos
        cam.rotation_euler = (V(target) - V(pos)).to_track_quat("-Z", "Y").to_euler()
        cam.data.ortho_scale = scale
        scene.render.resolution_x, scene.render.resolution_y = res
        scene.render.filepath = os.path.join(RENDERS, fn)
        bpy.ops.render.render(write_still=True)

    for fn, pos in (("face_front.png", (0, -6, 1.635)), ("face_3q.png", (-3.6, -5, 1.70)), ("face_side.png", (-6, -.3, 1.635))):
        shot(fn, pos, target=(0, -.02, 1.635), scale=.36, res=(800, 800))
    if "--face-only" in sys.argv:
        shot("head_back.png", (4, 5, 2.6), target=(0, .01, 1.66), scale=.42, res=(800, 800))
        shot("head_top.png", (-2, -3, 5), target=(0, .01, 1.66), scale=.42, res=(800, 800))
        shot("turn_3q.png", (-5, -6.5, 1.6))
        sys.exit(0)
    shot("turn_front.png", (0, -8, .93))
    shot("turn_3q.png", (-5, -6.5, 1.6))
    shot("turn_side.png", (8, 0, .93))
    shot("turn_back.png", (0, 8, .93))
    shot("turn_back3q.png", (5, 6.5, 1.6))
    preview("Idle", 0)
    shot("pose_idle.png", (-4, -7, 1.3))
    preview("Walk", 0)
    shot("pose_walk.png", (7, -4, 1.1))
    preview("Run", 5)
    shot("pose_run.png", (7, -4, 1.1))
    preview("Cast", 20)
    shot("pose_cast.png", (-5, -6.5, 1.4), scale=2.3)
    rig.animation_data.action = None
    apply_pose({})
    scene.frame_set(0)
    for o in [o for o in scene.objects if o.type in {"LIGHT", "CAMERA"}]:
        bpy.data.objects.remove(o)
    rig.hide_render = False


if "--no-render" not in sys.argv:
    render_all()

# --------------------------------------------------------------------------
# Export
# --------------------------------------------------------------------------
ad = rig.animation_data
ad.action = None
for name, (act, f0, f1) in ACTIONS.items():
    tr = ad.nla_tracks.new()
    tr.name = name
    st = tr.strips.new(name, int(f0), act)
    st.name = name
    tr.mute = True
apply_pose({})
for im in bpy.data.images:
    if im.filepath_raw:
        im.pack()
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(EXPORT, "mage.blend"))
bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
for o in MESHES.values():
    o.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.export_scene.gltf(filepath=os.path.join(EXPORT, "mage.glb"), export_format="GLB", use_selection=True,
                          export_animations=True, export_animation_mode="NLA_TRACKS", export_yup=True,
                          export_skins=True, export_def_bones=False)
try:
    bpy.ops.export_scene.fbx(filepath=os.path.join(EXPORT, "mage.fbx"), use_selection=True, add_leaf_bones=False,
                             bake_anim=True, bake_anim_use_nla_strips=True, bake_anim_use_all_actions=False,
                             path_mode="COPY", embed_textures=True, mesh_smooth_type="FACE")
except Exception as e:  # FBX add-on missing in some bpy builds
    print("FBX export skipped:", e)
print("DONE")
