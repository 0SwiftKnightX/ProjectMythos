# Quirk recovered numerical methods — verified subset

These six numerical functions are translated from the user's supplied Quirk APK 0.15.11645. They are not invented prototype physics. This module is a verified subset of `u.Gizmo`, not the complete vehicle controller or a playable game.

Source APK SHA-256: `998d2cb3e5918d3c8ba03ba7fea29fcf8f542861e08fe56fada354293e73fa0c`.
ARM64 libil2cpp SHA-256: `d91cbd15caf56baf7d6c98df45d158e39c45238b391eac1d1a97e504269c7daa`.
Metadata SHA-256: `7e30b6bc0cf7478e54ca31f62649cd6e36ba7d2ec778fa2a6479a8894d73ee1f`.

| Port function | Original method | Native RVA |
| --- | --- | --- |
| compute_drag | u.Gizmo.ComputeDrag | 0x1430A4C |
| top_speed | u.Gizmo.get_topSpeed | 0x1430B04 |
| throttle_gain | u.Gizmo.get_throttleGain | 0x1430ACC |
| top_speed_flight | u.Gizmo.get_topSpeedFlight | 0x1430B3C |
| throttle_gain_flight | u.Gizmo.get_throttleGainFlight | 0x1430B78 |
| wing_roll_gain | u.Gizmo.get_wingRollGain | 0x14309AC |

The static defaults are recovered from `u.Gizmo..cctor` at RVA `0x1446F64`: drag gain `0.9f`, wing roll bounds `0` and `1.25`, flight throttle bounds `9` and `42`. The flight top-speed method specifically reads **AirAcceleration.Normalized**, despite its name. No clamp is added to the original operations.

## Validation

The recorded vectors were generated using Unicorn 2.1.4 to execute the original, unmodified ARM64 instructions. A small in-memory fixture supplies initialized IL2CPP class metadata, cached aggregate statistics, and the recovered static values. It does not invoke Unity, network providers, or the original app. Native instruction bytes were not patched. ELF `.eh_frame` FDE records establish the function boundaries.

Godot 4.8 stable ran the translated methods against **425 vectors; all 425 matched the original result's IEEE-754 float32 bits exactly**. The vectors cover the five normalized-stat functions at 70 input values each, including values outside [0,1], plus 75 nonzero-speed drag inputs. This establishes the tested arithmetic behavior, not universal equivalence, null/error behavior, a running Unity/Android session, or complete Gizmo physics.

GDScript uses 64-bit scalar floats, so explicit intermediate float32 conversions preserve the original calculation order and precision. The fixture covers initialized state; class initialization, missing data and aggregate-stat construction remain separate systems.

Run from this self-contained directory:

```bash
godot --headless --path . --script res://verify_math.gd
```

`verification-result.json` and `verification.log` record the actual run. The code is not connected to the provisional sandbox because complete Gizmo data, assets, collision/controller behavior and scene integration are still required.

The same 425 vectors also pass on Godot 4.3 stable; see verification-godot43-result.json.
