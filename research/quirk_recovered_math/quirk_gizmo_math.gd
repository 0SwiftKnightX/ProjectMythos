class_name QuirkRecoveredGizmoMath
extends RefCounted
## Direct translations of six numerical methods from Quirk ARM64 0.15.11645.
## These methods are complete; this class is not the complete u.Gizmo runtime.
## native-math-vectors.json is produced by executing original ARM64 instructions.
## Float32 rounding is explicit because GDScript scalar floats use 64 bits.
static var top_speed_drag_gain: float = 0.8999999761581421
static var min_wing_roll_gain: float = 0.0
static var max_wing_roll_gain: float = 1.25
static var min_throttle_gain_flight: float = 9.0
static var max_throttle_gain_flight: float = 42.0

static func _f32(value: float) -> float:
	return PackedFloat32Array([value])[0]

## RVA 0x1430A4C: FDIV(acc,topSpeed), FMUL(topSpeedDragGain).
static func compute_drag(top_speed_value: float, acceleration: float) -> float:
	return _f32(_f32(_f32(acceleration) / _f32(top_speed_value)) * _f32(top_speed_drag_gain))

## RVA 0x1430B04: uses TopSpeed.Normalized; no clamping in original.
static func top_speed(normalized_top_speed: float) -> float:
	return _f32(6.0 + _f32(30.0 * _f32(normalized_top_speed)))

## RVA 0x1430ACC: uses GroundAcceleration.Normalized.
static func throttle_gain(normalized_ground_acceleration: float) -> float:
	return _f32(6.0 + _f32(18.0 * _f32(normalized_ground_acceleration)))

## RVA 0x1430B3C: specifically uses AirAcceleration.Normalized.
static func top_speed_flight(normalized_air_acceleration: float) -> float:
	return _f32(7.5 + _f32(37.5 * _f32(normalized_air_acceleration)))

## RVA 0x1430B78: initialized bounds 9 and 42 from u.Gizmo .cctor.
static func throttle_gain_flight(normalized_air_acceleration: float) -> float:
	var span: float = _f32(_f32(max_throttle_gain_flight) - _f32(min_throttle_gain_flight))
	return _f32(_f32(min_throttle_gain_flight) + _f32(span * _f32(normalized_air_acceleration)))

## RVA 0x14309AC: initialized bounds 0 and 1.25 from u.Gizmo .cctor.
static func wing_roll_gain(normalized_handling: float) -> float:
	var span: float = _f32(_f32(max_wing_roll_gain) - _f32(min_wing_roll_gain))
	return _f32(_f32(min_wing_roll_gain) + _f32(span * _f32(normalized_handling)))
