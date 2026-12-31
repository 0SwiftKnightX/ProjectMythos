extends SceneTree
const Grid = preload("res://recovered/quirk_grid.gd")

func _initialize() -> void:
	var content: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://tests/data/native_grid_vectors.json"))
	var failures: Array = []
	for case in content["cases"]:
		var args: Array = case["args"]
		var actual: Array = []
		var expected: Array = []
		var coordinate := Vector3i.ZERO
		if args.size() == 3:
			coordinate = Vector3i(int(args[0]), int(args[1]), int(args[2]))
		if case.has("native_values"):
			var result: Vector3i
			if case["function"] == "to_voxel_c":
				result = Grid.to_voxel_c(coordinate)
			else:
				result = Grid.to_origin_relative(coordinate, int(case["span"][0]), int(case["span"][1]))
			actual = [result.x, result.y, result.z]
			for value in case["native_values"]:
				expected.append(int(value))
		else:
			expected = case["native_bits"]
			if case["function"] == "round_64":
				actual = [_bits(Grid.round_64(args[0]))]
			else:
				var result := Vector3.ZERO
				var v := Vector3(args[0], args[1], args[2])
				match case["function"]:
					"from_voxel_c": result = Grid.from_voxel_c(coordinate)
					"round_64_vector": result = Grid.round_64_vector(v)
					"world_position_aligned_to_grid": result = Grid.world_position_aligned_to_grid(v, case["origin"])
				actual = [_bits(result.x), _bits(result.y), _bits(result.z)]
		if actual != expected:
			failures.append({"case":case,"actual":actual})
	var report := {"cases":content["cases"].size(),"failures":failures.size(),"methods":6,"fixture":content["fixture"],"mismatches":failures}
	print(JSON.stringify(report))
	if not failures.is_empty():
		quit(1)
	else:
		quit(0)

func _bits(value: float) -> String:
	var bytes := PackedByteArray()
	bytes.resize(4)
	bytes.encode_float(0, value)
	return "%08x" % bytes.decode_u32(0)
