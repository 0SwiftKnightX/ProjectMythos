class_name QuirkGrid
extends RefCounted
## Original Grid methods in Unity source coordinates.

static func _f32(value: float) -> float:
	return PackedFloat32Array([value])[0]

static func _s16(value: int) -> int:
	var low := value & 0xffff
	return low - 65536 if low >= 32768 else low

static func to_voxel_c(coordinate: Vector3i) -> Vector3i:
	return Vector3i(_s16((_s16(coordinate.x) + 2048) >> 1), _s16(_s16(coordinate.y) >> 1), _s16((_s16(coordinate.z) + 2048) >> 1))

static func from_voxel_c(coordinate: Vector3i) -> Vector3:
	return Vector3(_s16(coordinate.x) * 2 - 2047, _s16(coordinate.y) * 2 + 1, _s16(coordinate.z) * 2 - 2047)

static func to_origin_relative(coordinate: Vector3i, span_x: int, span_z: int) -> Vector3i:
	return Vector3i(_s16(coordinate.x + int(span_x / 2.0) - 1024), _s16(coordinate.y), _s16(coordinate.z + int(span_z / 2.0) - 1024))

static func _round_even(value: float, single_addition: bool) -> float:
	# IL2CPP uses modf and explicit tie-to-even branches.
	var integral := ceilf(value) if value < 0.0 else floorf(value)
	var fraction := value - integral
	if fraction == 0.5 or fraction == -0.5:
		if int(integral) % 2 == 0:
			if integral == 0.0 and value < 0.0:
				return value * 0.0
			return integral
		var step := -1.0 if value < 0.0 else 1.0
		return _f32(integral + step) if single_addition else integral + step
	var shifted := value - 0.5 if value < 0.0 else value + 0.5
	if single_addition:
		shifted = _f32(shifted)
	var result := ceilf(shifted) if value < 0.0 else floorf(shifted)
	return value * 0.0 if result == 0.0 and value < 0.0 else result

static func round_64(value: float) -> float:
	# Original RoundToMultipleOf64 actually rounds to increments of1/64.
	return _f32(_f32(_round_even(_f32(_f32(value) * 64.0), false)) * 0.015625)

static func round_64_vector(value: Vector3) -> Vector3:
	return Vector3(round_64(value.x), round_64(value.y), round_64(value.z))

static func _aligned_axis(value: float, origin: float) -> float:
	var scaled := _f32(_f32(_f32(value) - _f32(origin)) * 0.5)
	var rounded := _f32(_round_even(scaled, true))
	return _f32(_f32(rounded + rounded) + _f32(origin))

static func world_position_aligned_to_grid(position: Vector3, voxel_origin: float) -> Vector3:
	# Original X/Z use Grid.voxelOrigin; Y always uses1, including Gizmo mode.
	return Vector3(_aligned_axis(position.x, voxel_origin), _aligned_axis(position.y, 1.0), _aligned_axis(position.z, voxel_origin))
