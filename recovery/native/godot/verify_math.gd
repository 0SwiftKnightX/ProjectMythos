extends SceneTree
func _initialize() -> void:
	var directory: String = get_script().resource_path.get_base_dir()
	var MathPort = load(directory.path_join("quirk_gizmo_math.gd"))
	var document = JSON.parse_string(FileAccess.get_file_as_string(directory.path_join("native-math-vectors.json")))
	if not document is Dictionary:
		push_error("Missing native vectors")
		quit(2)
		return
	var failures: Array = []
	var total: int = 0
	for case in document["cases"]:
		var result: float = Callable(MathPort, case["function"]).callv(case["args"])
		var encoded := PackedByteArray()
		encoded.resize(4)
		encoded.encode_float(0, result)
		var bits: String = "%08x" % encoded.decode_u32(0)
		total += 1
		if bits != case["native_bits"]:
			failures.append({"function": case["function"], "args": case["args"], "expected_bits": case["native_bits"], "actual_bits": bits})
	var report: Dictionary = {"godot_version": Engine.get_version_info(), "native_vector_cases": total, "bit_exact_passes": total - failures.size(), "failures": failures, "scope": "six recovered numerical methods; not complete gameplay or visual fidelity"}
	var file = FileAccess.open(directory.path_join("verification-result.json"), FileAccess.WRITE)
	file.store_string(JSON.stringify(report, "\t"))
	print(JSON.stringify(report))
	quit(0 if failures.is_empty() else 1)
