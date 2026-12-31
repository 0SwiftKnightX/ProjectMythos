# Quirk recovered scene reconstruction

This project contains authored Quirk geometry and serialized scene/prefab data, plus an explicitly labeled offline inspection application. It is a verified visual reconstruction subset, **not a completed gameplay or VR port**. Sign in locally with `admin` / `admin`; the account is development-only. The inspection camera and controls are new development tools. The source game systems are not replaced with invented mechanics.

## Included original content

| Selection | Recovered source content |
|---|---|
| GizmoBuildHomeMountain | 277 authored GameObjects, 233 renderers with a source mesh, 74 referenced mesh assets, 64 materials, 82 texture bindings/assets. One additional authored Text renderer has a null mesh; the original runtime generated it. |
| MesaRaceOutpost | 234 authored GameObjects, 205 mesh renderers, 25 referenced mesh assets and 15 materials. |
| UGA_lobby12 | All 603 original archive placements, 22 original voxel prefab roots, and the archive's named MesaRaceOutpost background. The prefab graph contains 49 GameObjects, 23 mesh assets and 25 materials. |

Each scene's `source_data/<scene>/scene.json` records source serialized-file identifiers, path IDs, object relationships, original transform values, renderer/material PPtrs, texture PPtrs and serialized component evidence. `evidence/scenes/` records conversion coverage and omissions. Mesh arrays come directly from the original Unity mesh data, not from procedural replacement geometry. Vertex colors and UV1 are retained, in addition to positions, normals, UV0 and submesh indices.

## Verified coordinate and resource mapping

The project consistently reflects the Unity X axis: position `(-x,y,z)`, quaternion `(x,-y,-z,w)`, unchanged local scale. This matches the prior UnityPy OBJ reflection. Original Unity triangle order is used directly in ArrayMesh; it has the same winding as the UnityPy OBJ reversal followed by Godot's OBJ importer reversal. UV coordinates become `(u,1-v)` to match vertically flipped decoded texture images. No source normal array is synthesized.

The validator independently evaluates quaternion-vector multiplication, rather than using the converter's Basis construction, and checks saved parent relations, transform values, activity flags, original vertex positions, submesh order, triangle indices and material slots. Binary `.scn` scenes and `.res` materials preserve floating-point values; the `.tscn` files are small wrappers. This avoids Godot 4.3 text-resource rounding, which initially changed a source position from `103.50080871582031` to `103.501`.

UGA placement follows the recovered native consumer at `0x17799e4`: instantiate the indexed prefab under the archive parent with `worldPositionStays=false`, assign the three decoded signed-short coordinates as local position, and assign the original cardinal quaternion. The prefab's local scale and child transforms remain intact. The unrelated biased `Grid.FromVoxelC` formula is not applied. All 603 incoming dye IDs in lobby12 are `-1`. Native evidence confirms 20 prefabs already have that dye and return without tinting; the other two declare `ignoreServerDyes=true` and also leave visual materials unchanged. See `evidence/native/lobby12-dye-validation.json`.

## Shader translation and current visual limits

The extracted original compiled GLSL is retained in `evidence/shaders/`. Material assignment uses source PPtrs and material property names. The mapped families include Simple, SimpleEnvironment, Unlit/Color, uGen Unlit_Texture, Unlit_Cutout, SimpleRedMask, FX_PanHorz, UVScrollHorz_EmissiveOpaque, Shader Forge UVScrollHorz_Unlit, and the two additive particle material families. Their recovered texture, tint, occlusion, emission, alpha cutoff and scroll equations are translated into Godot shaders. Source render-state records determine culling, depth writing and supported blend modes. Unsupported source shaders explicitly discard their pixels; they do not silently receive a gray replacement material.

Full pixel equivalence is not established. The following are actual remaining work:

- Unity main-light shadow-map sampling and cascade fade are not ported. The current shader inspection uses recovered direct and ambient expressions without original shadow attenuation.
- Unity's pipeline global ambient/color-space conventions have not been compared with an original runtime capture. RenderSettings and SceneLightObject values are retained and the native light-setting calls are documented. The original player selects gamma color space; identical engine output is not claimed.
- Decoded PNGs retain the base image. Original mip chains, sampling precision and render-queue equivalence need additional work; original sampler descriptors are recorded.
- Animation controllers, skinned deformation, particles, trails, line renderers, original text/UI generation and MonoBehaviour gameplay are retained as evidence but are not executed. A static mesh is not represented as a completed skeletal rig.
- Collider shape data is preserved as disabled inspection shapes. Original PhysX response, collision layers/matrices, triggers and physics materials are not implemented.
- The archive's 603 authored placements are represented. Its dynamic spawners, endless-runner rules, pickups, combat, editing, construction behavior and network replacements are not implemented by this scene converter.

## Rebuild and verify from this project

Godot 4.3 is the supported export target. From the project directory, using a Godot 4.3 binary:

```sh
godot --headless --editor --import
godot --headless --script res://tools/build_recovered_scene.gd -- --scene=GizmoBuildHomeMountain
godot --headless --script res://tools/build_recovered_scene.gd -- --scene=MesaRaceOutpost
godot --headless --script res://tools/build_recovered_scene.gd -- --scene=UGA_lobby12
godot --headless --script res://tests/validate_recovered_scenes.gd
```

The retained JSON arrays, shaders and texture files are sufficient to rebuild the represented scenes offline. The outer workspace's `integration/convert_unity_scene.py` performs fresh conversion from the APK extraction and audited reference manifests. Its `--world <decoded-archive.json>` mode resolves only the actual prefab roots used by that archive.

For real rendering, use a graphical display and run `tests/capture_recovered_scene.gd`. The workspace's `integration/tools/with_display.py` can provide Xvfb/Mesa rendering in a machine without a desktop. Its display is shared, so run capture jobs sequentially. The capture script signs in through the actual app and selects the requested source scene:

```sh
godot --audio-driver Dummy --script res://tests/capture_recovered_scene.gd -- --scene=GizmoBuildHomeMountain
godot --audio-driver Dummy --script res://tests/capture_recovered_scene.gd -- --scene=UGA_lobby12
```

Actual Godot 4.3/OpenGL captures are included in `evidence/`. The host Mesa driver reports a VSync capability warning, but these capture runs had no shader compilation or runtime errors. Godot 4.3's dummy headless renderer emitted a null-mesh diagnostic in the app login/logout test; the same app/scene path is clean with actual OpenGL and with Godot 4.8's headless renderer. Source geometry validation itself passes on 4.3.
