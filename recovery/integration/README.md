# Project Mythos original-scene recovery

This workspace rebuilds source recovery evidence and an offline scene inspection app from the supplied Quirk 0.15.11645 APK. It does not claim that complete Quirk gameplay has been ported.

## One command

```bash
python3 integration/run_pipeline.py
```

Place the supplied file at `input/quirk-0-15-11645.apk`, or pass `--apk PATH`. The required SHA256 is `998d2cb3e5918d3c8ba03ba7fea29fcf8f542861e08fe56fada354293e73fa0c`. Native addresses are specific to this APK; incompatible input is rejected.

The command verifies and extracts the APK, provisions pinned tools, reconstructs IL2CPP metadata if needed, decodes assets/custom components, resolves PPtrs, executes original native parity checks, rebuilds source scenes, validates them in Godot, and exports Android, Windows and Linux. Results and logs are written to `integration/pipeline-evidence/`.

Default selection: `GizmoBuildHomeMountain`, the 603 placements from `lobby12.uga`, and its metadata-selected `MesaRaceOutpost` background. `--scene NAME` and `--world FILE` may be repeated. `--targets android windows linux` selects exports. `--no-install` requires an existing toolchain and does not bypass verification gates.

## Launch

- Android: `integration/builds/android/MythosSceneInspection.apk`
- Windows: `integration/builds/windows/MythosSceneInspection.exe`
- Linux: `integration/builds/linux/MythosSceneInspection.x86_64`

The executables embed their resources and do not require Python, Unity, Google login, the SDK or the original APK at runtime. The local development login is **admin / admin**. Sign-out clears the local session. Use the scene selector, drag to orbit and zoom controls. The inspection controls are development tools, not recovered player movement.

Android exports are checked for a valid debug signature, required JSON resources and absence of the INTERNET permission. Export and signature checks do not constitute a physical-device play test. Windows PE export is also distinct from Windows runtime testing.

## Verification

The runner checks every APK member, original binary/metadata hashes, exact-byte custom component decoding, and unambiguous Unity file/path references. Original valid type trees supplement generated trees; two stripped settings objects remain exact opaque bytes.

It regenerates 425 original ARM64 Gizmo numerical fixtures, 2,471 Grid fixtures and the 24 original rotations. All 28 supplied UGA archives and 117,235 voxel records are compared against original native reader/writer results and the Godot codec. Bounds/corruption rejection tests are included. Allocation, UTF8/JSON and legacy Unity Euler host boundaries are documented in native evidence.

Scene tests compare hierarchy, transforms, activity flags, geometry, triangle ordering, material slots and original world placements. Relevant tests use real Mesa OpenGL rendering. Local login, failed login, scene loading and logout are tested. Exported Linux startup is checked separately. A denied strace/ptrace request is recorded as a blocked trace, never as proof of zero network calls.

Exit 1 indicates a failed gate; exit 2 indicates blocked required inputs. Exit 0 means the requested inspection build stages completed. The separate `complete_gameplay_port` flag remains false until full gameplay fidelity is established.

## Build environment and boundaries

Tested host: Debian 13 Linux x86-64, Python 3.12, standard graphics/C++ libraries, curl, unzip, tar, xz, jq, dpkg-deb, xdpyinfo and Python venv support. The installer uses workspace directories and publisher-verified archives. TLS verification stays enabled. Fresh setup on other distributions or architectures has not been verified.

Pinned tools include Godot 4.3/templates, OpenJDK 17, Android command-line tools12.0, API34, Build-Tools34.0.0, NDK23.2.8568313, CMake3.10.2.4988404, Il2CppDumper6.7.46/.NET6.0.36, UnityPy1.26.2, TypeTreeGeneratorAPI0.0.10, Unicorn2.1.4 and pinned disassembly dependencies. Exact download digests are recorded in `ci/android/export-toolchain.json`. Xvfb supplies a real software-rendered display for renderer checks.

First source setup downloads several gigabytes of development tools. Build-time downloading is separate from application runtime. The executable builds do not fetch those tools. The private bundle may contain cached recovery evidence; the runner verifies the source identities before using it.

Complete construction interactions, original MonoBehaviour execution, player/vehicle physics, animations, original UI, effects, material/shader equality, all worlds as playable games, LAN multiplayer and VR remain unfinished. Unsupported components are retained as evidence; scene reports identify unsupported rendering behavior. See `godot/RECONSTRUCTION.md` for the measured scene coverage and limitations.

The uploaded APK, full native dumps, converted artwork, debug signing key, installed tools and generated builds are excluded from Git. Keep them in the private recovery workspace or Library bundle.
