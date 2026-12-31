# Recovered Quirk Grid methods

These six methods come from the supplied APK's ARM64 code. They retain Unity coordinates; the renderer applies its separate X reflection.

| Godot method | Original ARM64 RVA |
| --- | --- |
| `to_voxel_c` | `0x1750fac` |
| `from_voxel_c` | `0x1750fd8` |
| `to_origin_relative` | `0x1751034` |
| `round_64_vector` | `0x17510d8` |
| `round_64` | `0x17511c4` |
| `world_position_aligned_to_grid` | `0x17522fc` |

The original name `RoundToMultipleOf64` does not describe its actual constants: the instructions multiply by 64, round with ties to even, then multiply by 1/64. The implementation follows these instructions, including float32 intermediate rounding and signed zero. Godot's ordinary halfway rounding is not substituted.

Grid alignment uses the stored voxel origin for X/Z, but Y always uses 1. Cell conversion retains signed 16-bit wrapping and the original biases. It must not be applied to a UGA record merely because its field is named `grid_position`: the original archive consumer reads those shorts directly as local position, sets local rotation and retains prefab scale.

## Verification

The emulator runs the original method bodies and Vector3 constructor without patching their instructions. Initialized IL2CPP class state and the imported C `modf` operation are explicit host fixtures. The ELF relocation is verified to name `modf` before that fixture is installed.

`native_grid_vectors.json` records binary and method-body hashes, addresses and 2,471 original-execution cases. The Godot test compares exact signed-coordinate results and float32 bits. All 2,471 cases pass in Godot 4.3. They cover signed 16-bit boundaries, wrapping, odd spans, negative coordinates, halfway ties, signed zero, both original voxel origins and deterministic finite random inputs. This finite verification does not claim NaN/infinity behavior, every possible input or complete game equivalence.

```sh
python3 integration/native/emulate_grid.py
godot --headless --path integration/godot --script res://tests/grid_native_test.gd
```
