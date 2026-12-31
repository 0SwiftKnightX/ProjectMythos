class_name QuirkArchive
extends RefCounted
## Recovered original GameArchive.DeserializeVoxelsPure and SerializeVoxels format.
const MAX_UNCOMPRESSED_BYTES: int = 64 * 1024 * 1024
const CARDINAL: Array = [[0.0,0.0,0.0,1.0],[0.0,0.7071067690849304,0.0,0.7071067690849304],[0.0,1.0,0.0,0.0],[0.0,-0.7071067690849304,0.0,0.7071067690849304],[0.0,0.0,0.7071067690849304,0.7071067690849304],[0.5,0.5,0.5,0.5],[0.7071067690849304,0.7071067690849304,0.0,0.0],[-0.5,-0.5,0.5,0.5],[0.0,0.0,-0.7071067690849304,0.7071067690849304],[-0.5,0.5,-0.5,0.5],[-0.7071067690849304,0.7071067690849304,0.0,0.0],[0.5,-0.5,-0.5,0.5],[0.7071067690849304,0.0,0.0,0.7071067690849304],[0.5,0.5,-0.5,0.5],[0.0,0.7071067690849304,-0.7071067690849304,0.0],[0.5,-0.5,0.5,0.5],[1.0,0.0,0.0,0.0],[0.7071067690849304,0.0,-0.7071067690849304,0.0],[0.0,0.0,1.0,0.0],[0.7071067690849304,0.0,0.7071067690849304,0.0],[-0.7071067690849304,0.0,0.0,0.7071067690849304],[-0.5,0.5,0.5,0.5],[0.0,0.7071067690849304,0.7071067690849304,0.0],[-0.5,-0.5,-0.5,0.5]]

class ByteReader:
	extends RefCounted
	var bytes: PackedByteArray
	var position: int = 0
	var error: String = ""
	func _init(data: PackedByteArray) -> void:
		bytes = data
	func take(count: int) -> PackedByteArray:
		if count < 0 or position + count > bytes.size():
			error = "Truncated archive at byte %d" % position
			return PackedByteArray()
		var result := bytes.slice(position, position + count)
		position += count
		return result
	func integer(count: int, signed_value: bool = false) -> int:
		var data := take(count)
		if not error.is_empty():
			return 0
		var value: int = 0
		for index in range(count):
			value |= int(data[index]) << (index * 8)
		if signed_value and (value & (1 << (count * 8 - 1))) != 0:
			value -= 1 << (count * 8)
		return value
	func u7() -> int:
		var value: int = 0
		for shift in range(0, 35, 7):
			var byte_value := integer(1)
			if not error.is_empty():
				return 0
			value |= (byte_value & 127) << shift
			if byte_value < 128:
				if value > 0xffffffff:
					error = "U7 length exceeds UInt32"
				return value
		error = "Overlong U7 length"
		return 0

static func _failure(message: String) -> Dictionary:
	return {"ok": false, "error": message}

static func _float32(value: float) -> float:
	return PackedFloat32Array([value])[0]

static func pack_quaternion(quaternion: Quaternion) -> int:
	for index in range(CARDINAL.size()):
		var q: Array = CARDINAL[index]
		var x: float = _float32(quaternion.x * float(q[0]))
		var y: float = _float32(quaternion.y * float(q[1]))
		var z: float = _float32(quaternion.z * float(q[2]))
		var w: float = _float32(quaternion.w * float(q[3]))
		var dot: float = _float32(w + _float32(z + _float32(x + y)))
		if dot >= 0.9375 or dot <= -0.9375:
			return index
	return 0

static func legacy_rotation(units: Array) -> int:
	# Unity Quaternion.Euler uses Z thenX thenY, in original three-degree units.
	var x: float = deg_to_rad(float(units[0]) * 3.0)
	var y: float = deg_to_rad(float(units[1]) * 3.0)
	var z: float = deg_to_rad(float(units[2]) * 3.0)
	var q := Quaternion(Vector3.UP, y) * Quaternion(Vector3.RIGHT, x) * Quaternion(Vector3.BACK, z)
	return pack_quaternion(q)

static func decode_payload(bytes: PackedByteArray) -> Dictionary:
	var reader := ByteReader.new(bytes)
	var version := reader.integer(2, true)
	if version < 6 or version > 9:
		return _failure("Archive version outside verified6-9")
	var metadata_length := reader.u7()
	var metadata_bytes := reader.take(metadata_length)
	if not reader.error.is_empty():
		return _failure(reader.error)
	var metadata_text := metadata_bytes.get_string_from_utf8()
	var metadata = null
	if not metadata_text.is_empty():
		var parser := JSON.new()
		if parser.parse(metadata_text) != OK:
			return _failure("Invalid metadata JSON")
		metadata = parser.data
	var game_mode := reader.integer(1)
	var count := reader.integer(4, true)
	if not reader.error.is_empty():
		return _failure(reader.error)
	if count < 0 or count > 65535:
		return _failure("Voxel count outside original limit")
	var stride: int = 11 if version < 7 or version >= 9 else 9
	if reader.position + count * stride > bytes.size():
		return _failure("Truncated voxel records")
	var voxels: Array = []
	for index in range(count):
		var voxel_type := reader.integer(2)
		var grid: Array = [reader.integer(2, true), reader.integer(2, true), reader.integer(2, true)]
		var units: Array = []
		var stored_rotation: int = -1
		var packed_rotation: int
		if version < 7:
			units = [reader.integer(1, true), reader.integer(1, true), reader.integer(1, true)]
			packed_rotation = legacy_rotation(units)
		else:
			stored_rotation = reader.integer(1)
			packed_rotation = stored_rotation & 31
			if packed_rotation >= 24:
				return _failure("Invalid cardinal rotation index")
		var dye: int = -1
		if version >= 9:
			dye = ((reader.integer(2) - 1 + 32768) & 65535) - 32768
		voxels.append({"index": index, "voxel_type": voxel_type, "grid_position": grid,
			"packed_rotation": packed_rotation, "rotation_quaternion_xyzw": CARDINAL[packed_rotation],
			"stored_rotation_byte": stored_rotation, "legacy_euler_units": units, "dye_id": dye})
	var remaining: int = bytes.size() - reader.position
	if remaining != 0 and remaining != 4:
		return _failure("Unsupported instance-property data")
	if remaining == 4 and reader.integer(4) != 0:
		return _failure("Nonempty instance properties absent from original fixtures")
	return {"ok": true, "version": version, "metadata_text": metadata_text,
		"metadata": metadata, "game_mode": game_mode, "voxels": voxels,
		"property_count_present": remaining == 4}

static func decode_uncompressed(bytes: PackedByteArray) -> Dictionary:
	var reader := ByteReader.new(bytes)
	if reader.take(4) != "uga_".to_ascii_buffer():
		return _failure("Invalid UGA prefix")
	var version := reader.integer(4, true)
	var thumbnail_size := reader.integer(4, true)
	var thumbnail := reader.take(thumbnail_size)
	var payload_size := reader.integer(4, true)
	var payload_bytes := reader.take(payload_size)
	if not reader.error.is_empty():
		return _failure(reader.error)
	if reader.position != bytes.size():
		return _failure("Trailing archive bytes")
	var payload := decode_payload(payload_bytes)
	if not payload.ok:
		return payload
	if version != payload.version:
		return _failure("Outer/inner version mismatch")
	return {"ok": true, "prefix_version": version, "thumbnail": thumbnail, "payload": payload}

static func decode_uga(bytes: PackedByteArray) -> Dictionary:
	var raw := bytes.decompress_dynamic(MAX_UNCOMPRESSED_BYTES, FileAccess.COMPRESSION_GZIP)
	if raw.is_empty():
		return _failure("Invalid or oversized gzip container")
	return decode_uncompressed(raw)

static func _write_integer(bytes: PackedByteArray, value: int, count: int) -> void:
	for index in range(count):
		bytes.append((value >> (index * 8)) & 255)

static func _write_u7(bytes: PackedByteArray, value: int) -> void:
	while value >= 128:
		bytes.append((value & 127) | 128)
		value >>= 7
	bytes.append(value)

static func encode_payload(payload: Dictionary) -> PackedByteArray:
	var bytes := PackedByteArray()
	_write_integer(bytes, payload.version, 2)
	var metadata: PackedByteArray = payload.metadata_text.to_utf8_buffer()
	_write_u7(bytes, metadata.size())
	bytes.append_array(metadata)
	_write_integer(bytes, payload.game_mode, 1)
	_write_integer(bytes, payload.voxels.size(), 4)
	for voxel in payload.voxels:
		_write_integer(bytes, voxel.voxel_type, 2)
		for coordinate in voxel.grid_position:
			_write_integer(bytes, coordinate, 2)
		if payload.version < 7:
			for unit in voxel.legacy_euler_units:
				_write_integer(bytes, unit, 1)
		else:
			var stored: int = voxel.get("stored_rotation_byte", -1)
			var q: int = stored if stored >= 0 and (stored & 31) == int(voxel.packed_rotation) else int(voxel.packed_rotation)
			_write_integer(bytes, q, 1)
		if payload.version >= 9:
			_write_integer(bytes, (int(voxel.dye_id) + 1) & 65535, 2)
	if payload.property_count_present:
		_write_integer(bytes, 0, 4)
	return bytes

static func encode_uncompressed(archive: Dictionary) -> PackedByteArray:
	var bytes := "uga_".to_ascii_buffer()
	_write_integer(bytes, archive.prefix_version, 4)
	_write_integer(bytes, archive.thumbnail.size(), 4)
	bytes.append_array(archive.thumbnail)
	var payload := encode_payload(archive.payload)
	_write_integer(bytes, payload.size(), 4)
	bytes.append_array(payload)
	return bytes

static func encode_uga(archive: Dictionary) -> PackedByteArray:
	return encode_uncompressed(archive).compress(FileAccess.COMPRESSION_GZIP)
