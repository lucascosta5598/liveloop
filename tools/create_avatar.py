"""Build the original LiveLoop robot mascot as a rigged, animated GLB."""

from __future__ import annotations

import json
import math
from pathlib import Path

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
ASSET_DIR = ROOT / "assets" / "avatar"
OUTPUT_DIR = ROOT / "outputs"
BLEND_PATH = ASSET_DIR / "liveloop-avatar-v1.blend"
GLB_PATH = ASSET_DIR / "liveloop-avatar-v1.glb"
PREVIEW_PATH = OUTPUT_DIR / "LiveLoop-avatar-3D-preview.png"


def reset_scene() -> None:
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.actions, bpy.data.armatures, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
        for block in list(datablocks):
            if block.users == 0:
                datablocks.remove(block)


def material(name: str, color: tuple[float, float, float, float], metallic=0.0, roughness=0.4, emission=None, strength=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = color
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def put_in_collection(obj, collection) -> None:
    for current in list(obj.users_collection):
        current.objects.unlink(obj)
    collection.objects.link(obj)


def rounded_cube(name, location, scale, mat, bevel=0.16, collection=None):
    bpy.ops.mesh.primitive_cube_add(location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = (scale[0] / 2, scale[1] / 2, scale[2] / 2)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    modifier = obj.modifiers.new("Soft industrial edges", "BEVEL")
    modifier.width = bevel
    modifier.segments = 3
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    obj.data.materials.append(mat)
    if collection:
        put_in_collection(obj, collection)
    return obj


def uv_sphere(name, location, scale, mat, collection=None):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    if collection:
        put_in_collection(obj, collection)
    return obj


def cylinder(name, location, radius, depth, mat, rotation=(0, 0, 0), collection=None):
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=depth, location=location, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)
    bevel = obj.modifiers.new("Rounded caps", "BEVEL")
    bevel.width = min(radius * 0.2, 0.08)
    bevel.segments = 3
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=bevel.name)
    if collection:
        put_in_collection(obj, collection)
    return obj


def make_rig(collection):
    bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
    arm = bpy.context.object
    arm.name = "LiveLoop_Rig"
    arm.data.name = "LiveLoop_Rig"
    put_in_collection(arm, collection)
    edit = arm.data.edit_bones
    root = edit[0]
    root.name = "root"
    root.head = (0, 0, 0)
    root.tail = (0, 0, 0.7)

    def bone(name, head, tail, parent="root"):
        b = edit.new(name)
        b.head, b.tail = head, tail
        b.parent = edit.get(parent)
        return b

    bone("torso", (0, 0, 1.4), (0, 0, 2.8))
    bone("head", (0, 0, 2.8), (0, 0, 3.8), "torso")
    bone("face", (0, -0.45, 3.45), (0, -0.75, 3.45), "head")
    bone("arm.L", (0.8, 0, 2.75), (1.65, 0, 2.15), "torso")
    bone("forearm.L", (1.65, 0, 2.15), (1.75, 0, 1.35), "arm.L")
    bone("arm.R", (-0.8, 0, 2.75), (-1.65, 0, 2.15), "torso")
    bone("forearm.R", (-1.65, 0, 2.15), (-1.75, 0, 1.35), "arm.R")
    bone("leg.L", (0.45, 0, 1.45), (0.48, 0, 0.35), "root")
    bone("leg.R", (-0.45, 0, 1.45), (-0.48, 0, 0.35), "root")
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.show_in_front = True
    return arm


def parent_to_bone(obj, arm, bone_name):
    world = obj.matrix_world.copy()
    obj.parent = arm
    obj.parent_type = "BONE"
    obj.parent_bone = bone_name
    obj.matrix_world = world


def add_action(arm, name, duration, keys):
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = action
    bones = ["root", "torso", "head", "face", "arm.L", "forearm.L", "arm.R", "forearm.R", "leg.L", "leg.R"]
    for frame, changes in keys:
        for bone_name in bones:
            pose = arm.pose.bones[bone_name]
            pose.rotation_mode = "XYZ"
            values = changes.get(bone_name, {})
            pose.location = values.get("location", (0, 0, 0))
            pose.rotation_euler = values.get("rotation", (0, 0, 0))
            pose.scale = values.get("scale", (1, 1, 1))
            pose.keyframe_insert(data_path="location", frame=frame, group=bone_name)
            pose.keyframe_insert(data_path="rotation_euler", frame=frame, group=bone_name)
            pose.keyframe_insert(data_path="scale", frame=frame, group=bone_name)
    action.frame_start = 1
    action.frame_end = duration
    return action


def aim_at(obj, target=(0, 0, 2.1)):
    direction = Vector(target) - obj.location
    obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def build_avatar():
    reset_scene()
    avatar_collection = bpy.data.collections.new("LiveLoop Avatar")
    preview_collection = bpy.data.collections.new("Preview Only")
    bpy.context.scene.collection.children.link(avatar_collection)
    bpy.context.scene.collection.children.link(preview_collection)

    graphite = material("Graphite", (0.045, 0.065, 0.09, 1), metallic=0.72, roughness=0.24)
    slate = material("Slate", (0.12, 0.17, 0.22, 1), metallic=0.55, roughness=0.3)
    pearl = material("Pearl", (0.78, 0.86, 0.9, 1), metallic=0.18, roughness=0.25)
    screen = material("Face Screen", (0.004, 0.012, 0.018, 1), metallic=0.4, roughness=0.12)
    mint = material("Mint Emission", (0.03, 0.5, 0.38, 1), emission=(0.12, 1.0, 0.72), strength=7.0)
    cyan = material("Cyan Emission", (0.02, 0.34, 0.55, 1), emission=(0.1, 0.75, 1.0), strength=6.0)
    dark = material("Preview Floor", (0.012, 0.022, 0.038, 1), metallic=0.15, roughness=0.35)

    arm = make_rig(avatar_collection)
    parts = []

    def part(obj, bone):
        parent_to_bone(obj, arm, bone)
        parts.append(obj)
        return obj

    part(rounded_cube("Torso", (0, 0, 2.2), (1.55, 0.9, 1.4), graphite, 0.22, avatar_collection), "torso")
    part(rounded_cube("ChestPanel", (0, -0.48, 2.23), (0.98, 0.08, 0.78), slate, 0.1, avatar_collection), "torso")
    part(cylinder("ChestCore", (0, -0.56, 2.28), 0.22, 0.08, mint, rotation=(math.pi / 2, 0, 0), collection=avatar_collection), "torso")
    part(rounded_cube("Head", (0, 0, 3.55), (1.72, 1.08, 1.18), pearl, 0.28, avatar_collection), "head")
    part(rounded_cube("FaceDisplay", (0, -0.56, 3.55), (1.34, 0.08, 0.72), screen, 0.14, avatar_collection), "head")
    part(uv_sphere("Eye.L", (0.34, -0.63, 3.65), (0.11, 0.045, 0.13), mint, avatar_collection), "face")
    part(uv_sphere("Eye.R", (-0.34, -0.63, 3.65), (0.11, 0.045, 0.13), mint, avatar_collection), "face")
    for x in (-0.2, 0, 0.2):
        z = 3.38 - abs(x) * 0.28
        part(uv_sphere(f"Smile{x:+.1f}", (x, -0.635, z), (0.065, 0.03, 0.055), cyan, avatar_collection), "face")
    part(cylinder("Antenna", (0, 0, 4.35), 0.045, 0.46, slate, collection=avatar_collection), "head")
    part(uv_sphere("AntennaLight", (0, 0, 4.62), (0.12, 0.12, 0.12), mint, avatar_collection), "head")

    for side, sign in (("L", 1), ("R", -1)):
        part(uv_sphere(f"Shoulder.{side}", (1.02 * sign, 0, 2.72), (0.28, 0.32, 0.32), slate, avatar_collection), f"arm.{side}")
        upper = cylinder(f"UpperArm.{side}", (1.35 * sign, 0, 2.35), 0.18, 0.82, pearl, rotation=(0, math.radians(48 * sign), 0), collection=avatar_collection)
        part(upper, f"arm.{side}")
        lower = cylinder(f"Forearm.{side}", (1.68 * sign, 0, 1.76), 0.2, 0.68, graphite, rotation=(0, math.radians(10 * sign), 0), collection=avatar_collection)
        part(lower, f"forearm.{side}")
        part(uv_sphere(f"Hand.{side}", (1.76 * sign, -0.02, 1.35), (0.27, 0.24, 0.28), mint, avatar_collection), f"forearm.{side}")
        part(rounded_cube(f"Thigh.{side}", (0.44 * sign, 0, 1.05), (0.5, 0.65, 0.9), pearl, 0.18, avatar_collection), f"leg.{side}")
        part(rounded_cube(f"Boot.{side}", (0.46 * sign, -0.16, 0.35), (0.68, 1.0, 0.5), graphite, 0.18, avatar_collection), f"leg.{side}")

    idle = add_action(arm, "Idle", 48, [
        (1, {}),
        (24, {"root": {"location": (0, 0, 0.06)}, "head": {"rotation": (0.02, 0, 0.035)}, "arm.L": {"rotation": (0, 0.04, 0.04)}, "arm.R": {"rotation": (0, -0.04, -0.04)}}),
        (48, {}),
    ])
    add_action(arm, "Joy", 36, [
        (1, {}),
        (10, {"root": {"location": (0, 0, 0.28)}, "arm.L": {"rotation": (0, -0.25, -1.0)}, "arm.R": {"rotation": (0, 0.25, 1.0)}, "forearm.L": {"rotation": (0, 0, -0.55)}, "forearm.R": {"rotation": (0, 0, 0.55)}, "head": {"rotation": (0.08, 0, -0.08)}, "face": {"scale": (1.15, 1.15, 1.15)}}),
        (22, {"root": {"location": (0, 0, 0.08)}, "arm.L": {"rotation": (0, -0.15, -0.8)}, "arm.R": {"rotation": (0, 0.15, 0.8)}, "head": {"rotation": (-0.04, 0, 0.08)}}),
        (36, {}),
    ])
    add_action(arm, "Surprise", 30, [
        (1, {}),
        (8, {"root": {"location": (0, 0, 0.18)}, "head": {"scale": (1.12, 1.12, 1.12), "rotation": (-0.12, 0, 0)}, "face": {"scale": (1.45, 1.0, 1.45)}, "arm.L": {"rotation": (0, 0, -0.72)}, "arm.R": {"rotation": (0, 0, 0.72)}}),
        (22, {"head": {"scale": (1.08, 1.08, 1.08)}, "face": {"scale": (1.3, 1.0, 1.3)}, "arm.L": {"rotation": (0, 0, -0.6)}, "arm.R": {"rotation": (0, 0, 0.6)}}),
        (30, {}),
    ])
    add_action(arm, "Damage", 28, [
        (1, {}),
        (5, {"root": {"location": (0.15, 0, -0.08), "rotation": (0, 0.08, 0.18)}, "torso": {"rotation": (0.12, 0, -0.18)}, "head": {"rotation": (0.08, 0.12, 0.25)}, "face": {"scale": (0.45, 1, 0.4)}}),
        (10, {"root": {"location": (-0.12, 0, 0.02), "rotation": (0, -0.06, -0.16)}, "head": {"rotation": (-0.06, -0.1, -0.22)}, "face": {"scale": (0.65, 1, 0.35)}}),
        (17, {"root": {"location": (0.06, 0, 0)}, "head": {"rotation": (0.03, 0.06, 0.1)}}),
        (28, {}),
    ])
    arm.animation_data.action = idle

    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=2.65, depth=0.12, location=(0, 0, 0.02))
    floor = bpy.context.object
    floor.name = "PreviewPedestal"
    floor.data.materials.append(dark)
    bevel = floor.modifiers.new("Pedestal edge", "BEVEL")
    bevel.width = 0.12
    bevel.segments = 3
    put_in_collection(floor, preview_collection)
    bpy.ops.mesh.primitive_torus_add(major_radius=2.05, minor_radius=0.025, major_segments=64, minor_segments=12, location=(0, 0, 0.1))
    ring = bpy.context.object
    ring.name = "MintRing"
    ring.data.materials.append(mint)
    put_in_collection(ring, preview_collection)

    bpy.ops.object.light_add(type="AREA", location=(4.5, -5.5, 7.0))
    key = bpy.context.object
    key.name = "Key Light"
    key.data.energy = 1200
    key.data.shape = "DISK"
    key.data.size = 5.0
    aim_at(key)
    put_in_collection(key, preview_collection)
    bpy.ops.object.light_add(type="AREA", location=(-4.0, -1.5, 4.5))
    fill = bpy.context.object
    fill.name = "Mint Rim"
    fill.data.energy = 900
    fill.data.color = (0.18, 1.0, 0.72)
    fill.data.size = 4.0
    aim_at(fill)
    put_in_collection(fill, preview_collection)
    bpy.ops.object.light_add(type="AREA", location=(1.5, 4.0, 5.5))
    rim = bpy.context.object
    rim.name = "Cyan Rim"
    rim.data.energy = 1100
    rim.data.color = (0.1, 0.55, 1.0)
    rim.data.size = 3.0
    aim_at(rim)
    put_in_collection(rim, preview_collection)

    bpy.ops.object.camera_add(location=(6.8, -10.2, 5.3))
    camera = bpy.context.object
    camera.name = "Preview Camera"
    camera.data.lens = 62
    aim_at(camera, (0, 0, 2.25))
    put_in_collection(camera, preview_collection)
    scene = bpy.context.scene
    scene.camera = camera
    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 768
    scene.render.resolution_y = 768
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(PREVIEW_PATH)
    scene.render.film_transparent = False
    scene.world.color = (0.004, 0.008, 0.016)
    scene.frame_set(10)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))
    bpy.ops.render.render(write_still=True)

    bpy.ops.object.select_all(action="DESELECT")
    for obj in avatar_collection.all_objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = arm
    scene.frame_set(1)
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
        "name": "LiveLoop Reactive Robot",
        "version": "1.0.0",
        "model": GLB_PATH.name,
        "source": BLEND_PATH.name,
        "reactions": {"idle": "Idle", "gift_low": "Joy", "gift_high": "Surprise", "damage": "Damage"},
        "design_reference": "liveloop-avatar-concept-v1.png",
        "license": "Original LiveLoop project asset",
    }
    (ASSET_DIR / "avatar_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"LIVELOOP_AVATAR_READY blend={BLEND_PATH} glb={GLB_PATH} preview={PREVIEW_PATH}")


if __name__ == "__main__":
    ASSET_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    build_avatar()
