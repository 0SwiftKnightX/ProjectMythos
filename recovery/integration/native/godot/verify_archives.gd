extends SceneTree

func _initialize() -> void:
	var directory: String = get_script().resource_path.get_base_dir()
	var codec = load(directory.path_join("quirk_archive.gd"))
	var arguments: PackedStringArray = OS.get_cmdline_user_args()
	if arguments.size() < 3:
		printerr("Usage: -- archive_directory expected_json_directory report_path")
		quit(2)
		return
	var files := DirAccess.get_files_at(arguments[0])
	var failures: Array = []
	for truncated in [PackedByteArray(), PackedByteArray([6,0]), PackedByteArray([6,0,0]), PackedByteArray([6,0,0,8])]:
		var malformed: Dictionary = codec.decode_payload(truncated)
		if malformed.ok:
			failures.append({"error": "Truncated payload unexpectedly accepted", "size": truncated.size()})
	var records: Array = []
	var total_voxels: int = 0
	for file in files:
		if not file.ends_with(".uga"):
			continue
		var encoded := FileAccess.get_file_as_bytes(arguments[0].path_join(file))
		var raw := encoded.decompress_dynamic(64 * 1024 * 1024, FileAccess.COMPRESSION_GZIP)
		var decoded: Dictionary = codec.decode_uga(encoded)
		if not decoded.ok:
			failures.append({"file": file, "error": decoded.error})
			continue
		var expected = JSON.parse_string(FileAccess.get_file_as_string(arguments[1].path_join(file.get_basename() + ".json")))
		var voxels: Array = decoded.payload.voxels
		if voxels.size() != int(expected.voxel_count):
			failures.append({"file": file, "error": "Voxel count mismatch"})
			continue
		for index in range(voxels.size()):
			var actual: Dictionary = voxels[index]
			var reference: Dictionary = expected.voxels[index]
			for axis in range(3):
				var expected_coordinate: float = float(reference.grid_position[axis])
				var actual_coordinate: int = int(actual.grid_position[axis])
				if float(actual_coordinate) != expected_coordinate:
					failures.append({"file": file, "voxel": index, "field": "grid_position", "axis": axis, "actual": actual_coordinate, "expected": expected_coordinate})
			for key in ["voxel_type", "packed_rotation", "dye_id"]:
				if actual[key] != reference[key]:
					failures.append({"file": file, "voxel": index, "field": key})
		if codec.encode_uncompressed(decoded) != raw:
			failures.append({"file": file, "error": "Uncompressed bytes roundtrip mismatch"})
		var recompressed: Dictionary = codec.decode_uga(codec.encode_uga(decoded))
		if not recompressed.ok or codec.encode_uncompressed(recompressed) != raw:
			failures.append({"file": file, "error": "Gzip roundtrip mismatch"})
		total_voxels += voxels.size()
		records.append({"file": file, "version": decoded.payload.version, "voxel_count": voxels.size()})
		print(file, " ", voxels.size(), " exact original voxel records")
	var report := {"engine": Engine.get_version_info().string, "archives": records.size(), "voxel_records": total_voxels, "failures": failures, "records": records}
	var output := FileAccess.open(arguments[2], FileAccess.WRITE)
	output.store_string(JSON.stringify(report, "\t"))
	output.close()
	print("Archives:", records.size(), "; voxels:", total_voxels, "; failures:", failures.size())
	quit(0 if failures.is_empty() and records.size() == 28 else 1)
