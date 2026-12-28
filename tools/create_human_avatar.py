"""Create the original LiveLoop human balaclava avatar as an animated GLB."""

from __future__ import annotations

import json
import math
from pathlib import Path

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
ASSET_DIR = ROOT / "assets" / "avatar"
OUTPUT_DIR = ROOT / "outputs"
BLEND_PATH = ASSET_DIR / "liveloop-human-balaclava-v1.blend"
GLB_PATH = ASSET_DIR / "liveloop-human-balaclava-v1.glb"
PREVIEW_PATH = OUTPUT_DIR / "LiveLoop-human-balaclava-3D-preview.png"
REACTION_DIR = ASSET_DIR / "reactions"


def reset_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for data in (bpy.data.actions, bpy.data.armatures, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for block in list(data):
            if block.users == 0:
                data.remove(block)


def make_material(name, color, roughness=0.55, metallic=0.0, emission=None):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = color
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 2.2
    return mat


def move_to_collection(obj, collection):
    for current in list(obj.users_collection):
        current.objects.unlink(obj)
    collection.objects.link(obj)


def rounded_cube(name, location, dimensions, mat, bevel=0.04, collection=None):
    bpy.ops.mesh.primitive_cube_add(location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    modifier = obj.modifiers.new("Soft fabric edges", "BEVEL")
    modifier.width = bevel
    modifier.segments = 3
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    obj.data.materials.append(mat)
    if collection:
        move_to_collection(obj, collection)
    return obj


def sphere(name, location, scale, mat, collection=None, segments=40):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=24, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    bpy.ops.object.shade_smooth()
    if collection:
        move_to_collection(obj, collection)
    return obj


def cylinder_between(name, start, end, radius, mat, collection=None, vertices=32):
    start, end = Vector(start), Vector(end)
    direction = end - start
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=direction.length, location=(start + end) / 2)
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler = direction.to_track_quat("Z", "Y").to_euler()
    obj.data.materials.append(mat)
    bevel = obj.modifiers.new("Soft seam", "BEVEL")
    bevel.width = min(radius * 0.22, 0.025)
    bevel.segments = 3
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=bevel.name)
    bpy.ops.object.shade_smooth()
    if collection:
        move_to_collection(obj, collection)
    return obj


def make_rig(collection):
    bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
    rig = bpy.context.object
    rig.name = rig.data.name = "LiveLoop_Human_Rig"
    move_to_collection(rig, collection)
    edit = rig.data.edit_bones
    root = edit[0]
    root.name = "root"
    root.head, root.tail = (0, 0, 0), (0, 0, 0.18)

    def bone(name, head, tail, parent="root"):
        item = edit.new(name)
        item.head, item.tail = head, tail
        item.parent = edit.get(parent)
        return item

    bone("pelvis", (0, 0, 0.72), (0, 0, 0.95))
    bone("spine", (0, 0, 0.94), (0, 0, 1.35), "pelvis")
    bone("chest", (0, 0, 1.32), (0, 0, 1.58), "spine")
    bone("head", (0, 0, 1.55), (0, 0, 1.98), "chest")
    bone("eye.L", (0.078, -0.19, 1.86), (0.078, -0.24, 1.86), "head")
    bone("eye.R", (-0.078, -0.19, 1.86), (-0.078, -0.24, 1.86), "head")
    bone("upper_arm.L", (0.37, 0, 1.48), (0.58, 0, 1.20), "chest")
    bone("forearm.L", (0.58, 0, 1.20), (0.60, 0, 0.92), "upper_arm.L")
    bone("hand.L", (0.60, 0, 0.92), (0.60, -0.01, 0.77), "forearm.L")
    bone("upper_arm.R", (-0.37, 0, 1.48), (-0.58, 0, 1.20), "chest")
    bone("forearm.R", (-0.58, 0, 1.20), (-0.60, 0, 0.92), "upper_arm.R")
    bone("hand.R", (-0.60, 0, 0.92), (-0.60, -0.01, 0.77), "forearm.R")
    bone("thigh.L", (0.17, 0, 0.78), (0.18, 0, 0.42), "pelvis")
    bone("shin.L", (0.18, 0, 0.42), (0.18, 0, 0.09), "thigh.L")
    bone("foot.L", (0.18, 0, 0.10), (0.18, -0.23, 0.06), "shin.L")
    bone("thigh.R", (-0.17, 0, 0.78), (-0.18, 0, 0.42), "pelvis")
    bone("shin.R", (-0.18, 0, 0.42), (-0.18, 0, 0.09), "thigh.R")
    bone("foot.R", (-0.18, 0, 0.10), (-0.18, -0.23, 0.06), "shin.R")
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.show_in_front = True
    return rig


def parent_to_bone(obj, rig, bone_name):
    world = obj.matrix_world.copy()
    obj.parent = rig
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    obj.matrix_world = world


def add_action(rig, name, duration, keyframes):
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    rig.animation_data_create()
    rig.animation_data.action = action
    bones = [bone.name for bone in rig.pose.bones]
    for frame, changes in keyframes:
        for name_ in bones:
            pose = rig.pose.bones[name_]
            pose.rotation_mode = "XYZ"
            values = changes.get(name_, {})
            pose.location = values.get("location", (0, 0, 0))
            pose.rotation_euler = values.get("rotation", (0, 0, 0))
            pose.scale = values.get("scale", (1, 1, 1))
            pose.keyframe_insert(data_path="location", frame=frame, group=name_)
            pose.keyframe_insert(data_path="rotation_euler", frame=frame, group=name_)
            pose.keyframe_insert(data_path="scale", frame=frame, group=name_)
    action.frame_start, action.frame_end = 1, duration
    return action


def point_at(obj, target=(0, 0, 1.1)):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def build_avatar():
    reset_scene()
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    REACTION_DIR.mkdir(parents=True, exist_ok=True)
    avatar = bpy.data.collections.new("LiveLoop Human Avatar")
    preview = bpy.data.collections.new("Preview Only")
    bpy.context.scene.collection.children.link(avatar)
    bpy.context.scene.collection.children.link(preview)

    charcoal = make_material("Balaclava knit", (0.018, 0.022, 0.028, 1), roughness=0.92)
    hoodie = make_material("Charcoal hoodie", (0.045, 0.052, 0.064, 1), roughness=0.82)
    pants = make_material("Technical pants", (0.025, 0.032, 0.041, 1), roughness=0.72)
    accent = make_material("Muted teal accent", (0.035, 0.28, 0.28, 1), roughness=0.55)
    skin = make_material("Visible skin", (0.34, 0.19, 0.12, 1), roughness=0.58)
    eye_white = make_material("Eye white", (0.84, 0.84, 0.79, 1), roughness=0.32)
    iris = make_material("Human iris", (0.11, 0.24, 0.20, 1), roughness=0.25)
    pupil = make_material("Pupil", (0.004, 0.005, 0.006, 1), roughness=0.18)
    sole = make_material("Shoe sole", (0.06, 0.07, 0.08, 1), roughness=0.7)
    floor_mat = make_material("Preview floor", (0.008, 0.012, 0.018, 1), roughness=0.35)
    glow = make_material("LiveLoop teal", (0.02, 0.38, 0.34, 1), roughness=0.25, emission=(0.03, 0.58, 0.5))

    rig = make_rig(avatar)

    def part(obj, bone):
        parent_to_bone(obj, rig, bone)
        return obj

    part(rounded_cube("Hoodie torso", (0, 0, 1.25), (0.72, 0.38, 0.68), hoodie, 0.11, avatar), "spine")
    part(rounded_cube("Hoodie pocket", (0, -0.205, 1.11), (0.42, 0.035, 0.18), hoodie, 0.035, avatar), "spine")
    for side, x in (("L", 0.055), ("R", -0.055)):
        part(cylinder_between(f"Hood drawstring.{side}", (x, -0.222, 1.48), (x, -0.238, 1.30), 0.009, accent, avatar, 18), "chest")
        part(sphere(f"Hood drawstring end.{side}", (x, -0.239, 1.285), (0.016, 0.013, 0.021), accent, avatar, 20), "chest")
    part(rounded_cube("Teal undershirt", (0, -0.18, 0.91), (0.52, 0.035, 0.09), accent, 0.02, avatar), "pelvis")
    part(rounded_cube("Pants waist", (0, 0, 0.78), (0.58, 0.36, 0.30), pants, 0.08, avatar), "pelvis")
    part(sphere("Balaclava head", (0, 0, 1.79), (0.22, 0.195, 0.28), charcoal, avatar), "head")
    part(sphere("Eye opening skin", (0, -0.193, 1.86), (0.165, 0.018, 0.075), skin, avatar), "head")
    part(rounded_cube("Mask lower bridge", (0, -0.216, 1.80), (0.34, 0.022, 0.055), charcoal, 0.018, avatar), "head")

    for side, sign in (("L", 1), ("R", -1)):
        bone = f"eye.{side}"
        x = 0.076 * sign
        part(sphere(f"Eye white.{side}", (x, -0.216, 1.866), (0.055, 0.013, 0.026), eye_white, avatar, 28), bone)
        part(sphere(f"Iris.{side}", (x, -0.229, 1.866), (0.020, 0.009, 0.020), iris, avatar, 24), bone)
        part(sphere(f"Pupil.{side}", (x, -0.237, 1.866), (0.009, 0.005, 0.011), pupil, avatar, 20), bone)
        eyebrow = rounded_cube(f"Eyebrow.{side}", (x, -0.224, 1.917), (0.075, 0.014, 0.012), charcoal, 0.006, avatar)
        eyebrow.rotation_euler.y = math.radians(-5 * sign)
        part(eyebrow, bone)

    bpy.ops.mesh.primitive_torus_add(major_radius=0.255, minor_radius=0.052, major_segments=48, minor_segments=16, location=(0, 0, 1.55))
    hood = bpy.context.object
    hood.name = "Raised hood collar"
    hood.scale.y = 0.78
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    hood.data.materials.append(hoodie)
    move_to_collection(hood, avatar)
    part(hood, "chest")

    for side, sign in (("L", 1), ("R", -1)):
        part(sphere(f"Shoulder.{side}", (0.39 * sign, 0, 1.46), (0.145, 0.17, 0.165), hoodie, avatar), f"upper_arm.{side}")
        part(cylinder_between(f"Upper arm.{side}", (0.40 * sign, 0, 1.43), (0.55 * sign, 0, 1.18), 0.105, hoodie, avatar), f"upper_arm.{side}")
        part(cylinder_between(f"Forearm.{side}", (0.55 * sign, 0, 1.18), (0.58 * sign, -0.01, 0.91), 0.09, hoodie, avatar), f"forearm.{side}")
        part(sphere(f"Glove.{side}", (0.58 * sign, -0.015, 0.82), (0.085, 0.065, 0.12), charcoal, avatar), f"hand.{side}")
        part(cylinder_between(f"Thigh.{side}", (0.17 * sign, 0, 0.76), (0.18 * sign, 0, 0.43), 0.125, pants, avatar), f"thigh.{side}")
        part(cylinder_between(f"Shin.{side}", (0.18 * sign, 0, 0.41), (0.18 * sign, 0, 0.12), 0.105, pants, avatar), f"shin.{side}")
        part(rounded_cube(f"Sneaker.{side}", (0.18 * sign, -0.10, 0.085), (0.25, 0.43, 0.16), sole, 0.055, avatar), f"foot.{side}")
        part(rounded_cube(f"Shoe accent.{side}", (0.18 * sign, -0.235, 0.105), (0.18, 0.035, 0.035), accent, 0.01, avatar), f"foot.{side}")

    idle = add_action(rig, "Idle", 120, [
        (1, {}),
        (30, {"chest": {"scale": (1.008, 1.008, 1.012)}, "head": {"rotation": (0.008, 0, 0.012)}}),
        (58, {"eye.L": {"scale": (1, 1, 0.15)}, "eye.R": {"scale": (1, 1, 0.15)}}),
        (62, {}),
        (90, {"chest": {"scale": (0.996, 0.996, 0.998)}, "head": {"rotation": (-0.006, 0, -0.01)}}),
        (120, {}),
    ])
    add_action(rig, "Acknowledge", 40, [
        (1, {}),
        (12, {"head": {"rotation": (0.10, 0, 0.025)}, "upper_arm.R": {"rotation": (0.02, -0.06, 0.16)}, "forearm.R": {"rotation": (0, 0, 0.10)}}),
        (23, {"head": {"rotation": (-0.025, 0, -0.015)}, "upper_arm.R": {"rotation": (0, -0.03, 0.08)}}),
        (40, {}),
    ])
    add_action(rig, "SurpriseSubtle", 34, [
        (1, {}),
        (9, {"root": {"location": (0, 0.025, 0.025)}, "chest": {"rotation": (-0.045, 0, 0)}, "head": {"rotation": (-0.10, 0, 0)}, "eye.L": {"scale": (1.08, 1, 1.16)}, "eye.R": {"scale": (1.08, 1, 1.16)}, "upper_arm.L": {"rotation": (0, 0, -0.10)}, "upper_arm.R": {"rotation": (0, 0, 0.10)}}),
        (20, {"head": {"rotation": (-0.045, 0, 0)}, "eye.L": {"scale": (1.03, 1, 1.08)}, "eye.R": {"scale": (1.03, 1, 1.08)}}),
        (34, {}),
    ])
    add_action(rig, "DamageFlinch", 32, [
        (1, {}),
        (7, {"root": {"location": (0.045, 0, -0.015), "rotation": (0, 0, 0.055)}, "chest": {"rotation": (0.055, 0, -0.075)}, "head": {"rotation": (0.045, 0.06, 0.10)}, "eye.L": {"scale": (1, 1, 0.35)}, "eye.R": {"scale": (1, 1, 0.35)}}),
        (18, {"root": {"location": (-0.018, 0, 0)}, "head": {"rotation": (-0.015, -0.02, -0.035)}}),
        (32, {}),
    ])
    add_action(rig, "CelebrateSubtle", 48, [
        (1, {}),
        (14, {"root": {"location": (0, 0, 0.045)}, "head": {"rotation": (-0.035, 0, -0.035)}, "upper_arm.R": {"rotation": (-0.08, 0, 0.30)}, "forearm.R": {"rotation": (0, 0, 0.48)}}),
        (28, {"head": {"rotation": (0.06, 0, 0.025)}, "upper_arm.R": {"rotation": (-0.04, 0, 0.18)}, "forearm.R": {"rotation": (0, 0, 0.28)}}),
        (48, {}),
    ])
    add_action(rig, "Focus", 60, [
        (1, {}),
        (18, {"spine": {"rotation": (-0.025, 0, 0)}, "head": {"rotation": (0.018, 0, 0)}, "eye.L": {"scale": (1, 1, 0.82)}, "eye.R": {"scale": (1, 1, 0.82)}}),
        (42, {"spine": {"rotation": (-0.018, 0, 0)}, "head": {"rotation": (0.01, 0, 0.01)}}),
        (60, {}),
    ])
    rig.animation_data.action = idle

    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=1.25, depth=0.055, location=(0, 0, -0.015))
    floor = bpy.context.object
    floor.name = "Preview platform"
    floor.data.materials.append(floor_mat)
    move_to_collection(floor, preview)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.95, minor_radius=0.012, major_segments=64, minor_segments=12, location=(0, 0, 0.018))
    ring = bpy.context.object
    ring.name = "LiveLoop ring"
    ring.data.materials.append(glow)
    move_to_collection(ring, preview)

    for name, kind, location, energy, color, size in (
        ("Key", "AREA", (2.8, -3.6, 3.5), 850, (1.0, 0.88, 0.78), 3.0),
        ("Fill", "AREA", (-2.4, -1.7, 2.5), 600, (0.25, 0.72, 0.68), 2.6),
        ("Rim", "AREA", (1.5, 2.2, 2.8), 780, (0.08, 0.48, 0.52), 2.2),
    ):
        bpy.ops.object.light_add(type=kind, location=location)
        light = bpy.context.object
        light.name = name
        light.data.energy, light.data.color, light.data.shape, light.data.size = energy, color, "DISK", size
        point_at(light)
        move_to_collection(light, preview)

    bpy.ops.object.camera_add(location=(3.25, -5.3, 2.35))
    camera = bpy.context.object
    camera.name = "Preview Camera"
    camera.data.lens = 68
    point_at(camera, (0, 0, 1.05))
    move_to_collection(camera, preview)
    scene = bpy.context.scene
    scene.camera = camera
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 768
    scene.render.resolution_y = 1024
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(PREVIEW_PATH)
    scene.render.film_transparent = False
    scene.world.color = (0.004, 0.006, 0.010)
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))
    bpy.ops.render.render(write_still=True)

    reaction_frames = {
        "idle": ("Idle", 1),
        "gift_low": ("Acknowledge", 12),
        "gift_high": ("SurpriseSubtle", 9),
        "damage": ("DamageFlinch", 7),
        "victory": ("CelebrateSubtle", 14),
        "focus": ("Focus", 18),
    }
    reaction_previews = {}
    scene.render.resolution_x = 384
    scene.render.resolution_y = 512
    scene.render.film_transparent = True
    floor.hide_render = True
    ring.hide_render = True
    for reaction, (action_name, frame) in reaction_frames.items():
        rig.animation_data.action = bpy.data.actions[action_name]
        scene.frame_set(frame)
        filename = f"avatar-{reaction}.png"
        scene.render.filepath = str(REACTION_DIR / filename)
        bpy.ops.render.render(write_still=True)
        reaction_previews[reaction] = f"reactions/{filename}"
    floor.hide_render = False
    ring.hide_render = False
    scene.render.film_transparent = False
    rig.animation_data.action = idle
    scene.frame_set(1)

    bpy.ops.object.select_all(action="DESELECT")
    for obj in avatar.all_objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.gltf(
        filepath=str(GLB_PATH),
        export_format="GLB",
        use_selection=True,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_nla_strips=False,
        export_morph=False,
    )
    manifest = {
        "name": "LiveLoop Human Balaclava Host",
        "version": "1.0.0",
        "model": GLB_PATH.name,
        "source": BLEND_PATH.name,
        "preview": "liveloop-human-balaclava-preview.png",
        "reactions": {
            "idle": "Idle",
            "gift_low": "Acknowledge",
            "gift_high": "SurpriseSubtle",
            "damage": "DamageFlinch",
            "victory": "CelebrateSubtle",
            "focus": "Focus",
        },
        "reaction_previews": reaction_previews,
        "design_reference": "liveloop-human-balaclava-concept-v1.png",
        "license": "Original LiveLoop project asset",
    }
    (ASSET_DIR / "human_avatar_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (ASSET_DIR / "avatar_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"LIVELOOP_HUMAN_AVATAR_READY blend={BLEND_PATH} glb={GLB_PATH} preview={PREVIEW_PATH}")


if __name__ == "__main__":
    build_avatar()
