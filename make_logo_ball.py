"""Create a metallic 3D logo ball and a seamless 360-degree rotation loop.

Run:
  blender -b --python make_logo_ball.py -- --preview
  blender -b Logo_Metallic_Ball.blend -a

The SVG emblem is sampled, triangulated, subdivided, and projected onto the
front of a sphere. The emblem is a closed, raised metallic mesh, not a decal.
All materials are procedural and the finished .blend has no external assets.
"""
import math
import os
import re
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
SVG_PATH = os.path.join(OUT_DIR, "Group 1410122916.svg")
BLEND_PATH = os.path.join(OUT_DIR, "Logo_Metallic_Ball.blend")
PREVIEW_ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
RADIUS = 2.0
ICON_RADIUS = 67.9859
FPS = 30
FRAME_COUNT = 150  # five seconds; frame 151 duplicates frame 1


def linear_hex(value):
    """Convert an sRGB hex color to Blender's linear color values."""
    channels = [int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
                 for c in channels) + (1.0,)


def metallic_material(name, color, roughness, bump_distance):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    shader = nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = color
    shader.inputs["Metallic"].default_value = 0.9
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Coat Weight"].default_value = 0.22
    shader.inputs["Coat Roughness"].default_value = 0.16

    # Very fine surface variation: visible in highlights, not a coarse texture.
    noise = nodes.new("ShaderNodeTexNoise")
    noise.name = "Microscopic metal grain"
    noise.inputs["Scale"].default_value = 185.0
    noise.inputs["Detail"].default_value = 2.0
    noise.inputs["Roughness"].default_value = 0.65
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.13
    bump.inputs["Distance"].default_value = bump_distance
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])

    roughness_map = nodes.new("ShaderNodeMapRange")
    roughness_map.inputs["From Min"].default_value = 0.0
    roughness_map.inputs["From Max"].default_value = 1.0
    roughness_map.inputs["To Min"].default_value = roughness - 0.035
    roughness_map.inputs["To Max"].default_value = roughness + 0.035
    links.new(noise.outputs["Fac"], roughness_map.inputs["Value"])
    links.new(roughness_map.outputs["Result"], shader.inputs["Roughness"])
    return mat


def parse_svg_path(path_data, samples_per_curve=28):
    """Sample the logo's absolute M/L/C/Z SVG path into one closed outline."""
    tokens = re.findall(r"[MLCZmlcz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", path_data)
    points = []
    pos = 0
    current = Vector((0.0, 0.0))
    while pos < len(tokens):
        command = tokens[pos]
        pos += 1
        if command == "M":
            current = Vector((float(tokens[pos]), float(tokens[pos + 1])))
            points.append(current.copy())
            pos += 2
        elif command == "L":
            current = Vector((float(tokens[pos]), float(tokens[pos + 1])))
            points.append(current.copy())
            pos += 2
        elif command == "C":
            start = current.copy()
            control1 = Vector((float(tokens[pos]), float(tokens[pos + 1])))
            control2 = Vector((float(tokens[pos + 2]), float(tokens[pos + 3])))
            end = Vector((float(tokens[pos + 4]), float(tokens[pos + 5])))
            pos += 6
            for step in range(1, samples_per_curve + 1):
                t = step / samples_per_curve
                u = 1.0 - t
                point = (u ** 3 * start + 3 * u * u * t * control1
                         + 3 * u * t * t * control2 + t ** 3 * end)
                points.append(point)
            current = end
        elif command in ("Z", "z"):
            if points[-1] != points[0]:
                points.append(points[0].copy())
        else:
            raise ValueError("Unsupported SVG command: " + command)
    if (points[-1] - points[0]).length < 1e-6:
        points.pop()
    return points


def icon_to_ball(point, surface_radius):
    """Map SVG disk coordinates to the camera-facing hemisphere."""
    x = (point.x - ICON_RADIUS) / ICON_RADIUS * RADIUS
    z = (ICON_RADIUS - point.y) / ICON_RADIUS * RADIUS
    radial_squared = min((x * x + z * z) / (RADIUS * RADIUS), 0.9999)
    direction = Vector((x, -RADIUS * math.sqrt(1.0 - radial_squared), z)).normalized()
    return direction * surface_radius


def build_emblem(svg_source, material, rig):
    path_match = re.search(r'<path\s+d="([^"]+)"', svg_source)
    if not path_match:
        raise ValueError("No SVG path found")
    outline = parse_svg_path(path_match.group(1))
    flat = [Vector(((p.x - ICON_RADIUS) / ICON_RADIUS * RADIUS,
                    (ICON_RADIUS - p.y) / ICON_RADIUS * RADIUS, 0.0)) for p in outline]
    triangles = tessellate_polygon([flat])
    lookup = {tuple(v): i for i, v in enumerate(flat)}
    # Blender 5.3 returns indices; older versions returned Vector references.
    faces = [tuple(v if isinstance(v, int) else lookup[tuple(v)] for v in triangle)
             for triangle in triangles]

    mesh = bpy.data.meshes.new("Emblem_surface_mesh")
    mesh.from_pydata([tuple(v) for v in flat], [], faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    # Fine surface triangles allow the filled emblem to follow the sphere.
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=5, use_grid_fill=True)

    # Reconstruct SVG coordinates in x/z, then bend the filled surface onto
    # the orange sphere. The rear copy makes the emblem a closed 3D solid.
    front_radius = RADIUS + 0.026
    back_radius = RADIUS - 0.030
    for vert in bm.verts:
        x, z = float(vert.co.x), float(vert.co.y)
        svg_point = Vector((x / RADIUS * ICON_RADIUS + ICON_RADIUS,
                            ICON_RADIUS - z / RADIUS * ICON_RADIUS))
        vert.co = icon_to_ball(svg_point, front_radius)
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    boundary_edges = [edge for edge in bm.edges if len(edge.link_faces) == 1]
    front_faces = [tuple(v.index for v in face.verts) for face in bm.faces]
    front_coords = [tuple(v.co) for v in bm.verts]
    rear_coords = [tuple(v.co.normalized() * back_radius) for v in bm.verts]
    rear_faces = [tuple(i + len(front_coords) for i in reversed(face)) for face in front_faces]
    sides = [(edge.verts[0].index, edge.verts[1].index,
              edge.verts[1].index + len(front_coords), edge.verts[0].index + len(front_coords))
             for edge in boundary_edges]
    bm.free()

    solid = bpy.data.meshes.new("Raised_emblem_solid")
    solid.from_pydata(front_coords + rear_coords, [], front_faces + rear_faces + sides)
    solid.update()
    solid.materials.append(material)
    final_bm = bmesh.new()
    final_bm.from_mesh(solid)
    bmesh.ops.recalc_face_normals(final_bm, faces=list(final_bm.faces))
    final_bm.to_mesh(solid)
    final_bm.free()
    for poly in solid.polygons:
        poly.use_smooth = True

    emblem = bpy.data.objects.new("Logo_emblem_3D", solid)
    bpy.context.collection.objects.link(emblem)
    emblem.parent = rig
    emblem["Description"] = "Raised SVG emblem conforming to the sphere; closed solid mesh"
    print("EMBLEM", len(solid.vertices), "verts,", len(solid.polygons), "faces")
    return emblem


def add_area(name, location, energy, size, color=(1, 1, 1), size_y=None):
    light = bpy.data.lights.new(name, "AREA")
    light.energy = energy
    light.color = color
    if size_y is None:
        light.shape = "DISK"
        light.size = size
    else:
        light.shape = "RECTANGLE"
        light.size = size
        light.size_y = size_y
    obj = bpy.data.objects.new(name, light)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (-Vector(location)).to_track_quat("-Z", "Y").to_euler()
    return obj


def linearize_animation(obj):
    """Handle both legacy and layered Action APIs."""
    anim = obj.animation_data
    action = anim.action
    curves = []
    if hasattr(action, "fcurves"):
        curves.extend(action.fcurves)
    if hasattr(action, "layers"):
        for layer in action.layers:
            for strip in layer.strips:
                bag = strip.channelbag(anim.action_slot)
                if bag:
                    curves.extend(bag.fcurves)
    for curve in curves:
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"
        curve.modifiers.new("CYCLES")


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 0.1

rig = bpy.data.objects.new("Logo_ball_rotation", None)
bpy.context.collection.objects.link(rig)
rig.empty_display_type = "PLAIN_AXES"
rig.empty_display_size = 0.65
rig["Animation"] = "Frames 1-150: one seamless 360-degree rotation at 30 fps"

orange = metallic_material("Orange_polished_metal", linear_hex("FF521D"), 0.24, 0.006)
graphite = metallic_material("Graphite_polished_emblem", linear_hex("1F1F1F"), 0.21, 0.003)

bpy.ops.mesh.primitive_uv_sphere_add(segments=256, ring_count=128, radius=RADIUS)
ball = bpy.context.object
ball.name = "Orange_metallic_ball"
ball.data.name = "Orange_ball_sphere"
ball.data.materials.append(orange)
for polygon in ball.data.polygons:
    polygon.use_smooth = True
ball.parent = rig
ball["Design"] = "Spherical interpretation of the orange circular logo"
ball["Radius"] = RADIUS

with open(SVG_PATH, encoding="utf-8") as source_file:
    svg_source = source_file.read()
build_emblem(svg_source, graphite, rig)

rig.rotation_mode = "XYZ"
rig.rotation_euler = (0, 0, 0)
rig.keyframe_insert(data_path="rotation_euler", index=2, frame=1)
rig.rotation_euler.z = math.tau
rig.keyframe_insert(data_path="rotation_euler", index=2, frame=FRAME_COUNT + 1)
linearize_animation(rig)

# Dark studio floor with a broad reflection and soft contact shadow.
bpy.ops.mesh.primitive_plane_add(size=200, location=(0, 0, -RADIUS - 0.012))
floor = bpy.context.object
floor.name = "Studio_floor"
material = bpy.data.materials.new("Studio_charcoal")
material.use_nodes = True
floor_shader = material.node_tree.nodes.get("Principled BSDF")
floor_shader.inputs["Base Color"].default_value = linear_hex("171A20")
floor_shader.inputs["Metallic"].default_value = 0.28
floor_shader.inputs["Roughness"].default_value = 0.3
floor.data.materials.append(material)

camera_data = bpy.data.cameras.new("Camera")
camera = bpy.data.objects.new("Camera", camera_data)
bpy.context.collection.objects.link(camera)
camera.location = (0, -12, 1.0)
target = Vector((0, 0, -0.02))
camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
camera_data.type = "ORTHO"
camera_data.ortho_scale = 6.15
camera_data.lens = 70
scene.camera = camera

add_area("Key_softbox", (-4.0, -5.0, 5.5), 1700, 4.5, (1.0, 0.92, 0.84), 7.0)
add_area("Fill_softbox", (5.0, -3.5, 2.2), 1050, 4.0, (0.78, 0.88, 1.0), 5.5)
add_area("Rim_strip", (1.0, 3.5, 4.2), 2100, 3.0, (1.0, 0.86, 0.70), 5.5)
add_area("Top_strip", (-2.0, 0.0, 6.5), 650, 2.0, (1.0, 1.0, 1.0), 4.0)
add_area("Front_emblem_light", (0, -6.5, 0.8), 140, 3.0, (1.0, 1.0, 1.0), 3.0)

world = bpy.data.worlds.new("Studio_world")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.24, 0.28, 0.35, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.45
scene.world = world

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 24
scene.cycles.use_denoising = True
scene.cycles.adaptive_threshold = 0.035
scene.cycles.max_bounces = 8
scene.cycles.glossy_bounces = 4
scene.render.resolution_x = 1080
scene.render.resolution_y = 1080
scene.render.resolution_percentage = 100
scene.render.fps = FPS
scene.frame_start = 1
scene.frame_end = FRAME_COUNT
if hasattr(scene.render, "use_motion_blur"):
    scene.render.use_motion_blur = True
    scene.render.motion_blur_shutter = 0.25
scene.view_settings.view_transform = "AgX"
try:
    scene.view_settings.look = "AgX - Medium High Contrast"
except TypeError:
    pass

# The delivered blend is ready to render the complete video directly.
scene.render.image_settings.media_type = "VIDEO"
scene.render.image_settings.file_format = "FFMPEG"
scene.render.image_settings.color_mode = "RGB"
scene.render.ffmpeg.format = "MPEG4"
scene.render.ffmpeg.codec = "H264"
scene.render.ffmpeg.constant_rate_factor = "HIGH"
scene.render.ffmpeg.ffmpeg_preset = "GOOD"
scene.render.ffmpeg.audio_codec = "NONE"
scene.render.filepath = "//Logo_Metallic_Ball.mp4"

for name, frame in (("LOGO FRONT", 1), ("QUARTER TURN", 38), ("BACK", 76),
                    ("THREE-QUARTER TURN", 113), ("LOOP END", 150)):
    scene.timeline_markers.new(name, frame=frame)

bpy.data.texts.new("Logo_source.svg").write(svg_source)
with open(__file__, encoding="utf-8") as generator:
    bpy.data.texts.new("make_logo_ball.py").write(generator.read())
notes = bpy.data.texts.new("README")
notes.write("METALLIC LOGO BALL\n\n"
            "Orange metallic sphere with a raised graphite SVG emblem.\n"
            "The orange ball and emblem are parented to Logo_ball_rotation.\n"
            "Frames 1-150 form a five-second seamless loop at 30 fps.\n"
            "Frame 151 is the 360-degree endpoint and is intentionally excluded.\n"
            "The original SVG and generator script are embedded as text blocks.\n"
            "All materials and geometry are self-contained.\n"
            "Render Animation writes Logo_Metallic_Ball.mp4 (H.264, 1080x1080).\n")
scene.frame_set(1)
bpy.ops.object.select_all(action="DESELECT")
rig.select_set(True)
bpy.context.view_layer.objects.active = rig
bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
print("BLEND SAVED", BLEND_PATH)

if "--preview" in PREVIEW_ARGS:
    scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = os.path.join(OUT_DIR, "Logo_Metallic_Ball_preview.png")
    bpy.ops.render.render(write_still=True)
    print("PREVIEW RENDERED", scene.render.filepath)
