extends Node3D
## Inspection controls and lighting are port tools, not reconstructed player logic.

const Session = preload("res://app/local_session.gd")
var session = Session.new()
var source_root: Node3D
var observer: Camera3D
var source_scene: Node3D
var login_panel: Control
var inspection_panel: Control
var username: LineEdit
var password: LineEdit
var message: Label
var status: Label
var scene_picker: OptionButton
var scene_paths: Array[String] = []
var scene_center := Vector3.ZERO
var radius := 12.0
var yaw := 0.5
var pitch := -0.35
var _orbiting := false

func _ready() -> void:
	source_root = Node3D.new()
	source_root.name = "RecoveredSource"
	add_child(source_root)
	var rig := Node3D.new()
	rig.name = "InspectionObserverAndLighting"
	add_child(rig)
	observer = Camera3D.new()
	observer.name = "InspectionCamera"
	observer.near = 0.05
	observer.far = 20000.0
	rig.add_child(observer)
	observer.current = true
	var light := DirectionalLight3D.new()
	light.name = "InspectionLight"
	light.rotation_degrees = Vector3(-45.0, -25.0, 0.0)
	rig.add_child(light)
	var world := WorldEnvironment.new()
	world.name = "InspectionEnvironment"
	world.environment = Environment.new()
	world.environment.background_mode = Environment.BG_COLOR
	world.environment.background_color = Color(0.055, 0.065, 0.08)
	world.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	world.environment.ambient_light_color = Color.WHITE
	world.environment.ambient_light_energy = 0.45
	rig.add_child(world)
	_make_ui()
	_refresh_catalog()
	_update_camera()
	print("MYTHOS_INSPECTION_READY: local development session")

func _make_ui() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	var canvas := Control.new()
	canvas.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	canvas.mouse_filter = Control.MOUSE_FILTER_IGNORE
	layer.add_child(canvas)
	login_panel = PanelContainer.new()
	login_panel.set_anchors_and_offsets_preset(Control.PRESET_CENTER)
	login_panel.offset_left = -225.0
	login_panel.offset_right = 225.0
	login_panel.offset_top = -190.0
	login_panel.offset_bottom = 190.0
	canvas.add_child(login_panel)
	var margin := MarginContainer.new()
	for side in ["left", "top", "right", "bottom"]:
		margin.add_theme_constant_override("margin_" + side, 24)
	login_panel.add_child(margin)
	var form := VBoxContainer.new()
	form.add_theme_constant_override("separation", 12)
	margin.add_child(form)
	_label(form, "PROJECT MYTHOS", 26)
	_label(form, "Original scene inspection", 20)
	_label(form, "Local development login | Offline", 16)
	username = LineEdit.new()
	username.placeholder_text = "Username"
	username.text = "admin"
	username.custom_minimum_size.y = 44
	form.add_child(username)
	password = LineEdit.new()
	password.placeholder_text = "Password (admin)"
	password.secret = true
	password.custom_minimum_size.y = 44
	password.text_submitted.connect(func(_text: String): _sign_in())
	form.add_child(password)
	_button(form, "Open recovered scenes", _sign_in)
	message = _label(form, "Development account: admin / admin", 15)
	message.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	inspection_panel = PanelContainer.new()
	inspection_panel.set_anchors_and_offsets_preset(Control.PRESET_TOP_WIDE)
	inspection_panel.offset_bottom = 146.0
	inspection_panel.hide()
	canvas.add_child(inspection_panel)
	var toolbar := VBoxContainer.new()
	inspection_panel.add_child(toolbar)
	var row := HBoxContainer.new()
	toolbar.add_child(row)
	scene_picker = OptionButton.new()
	scene_picker.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	scene_picker.custom_minimum_size.y = 44.0
	scene_picker.item_selected.connect(_select_scene)
	row.add_child(scene_picker)
	_button(row, "Reset view", _frame_source)
	_button(row, "Whole scene", func(): _frame_source(true))
	_button(row, "−", func(): _zoom(1.15))
	_button(row, "+", func(): _zoom(1.0 / 1.15))
	_button(row, "Sign out", _sign_out)
	status = _label(toolbar, "", 17)
	status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_label(toolbar, "Inspection camera and lighting · Drag to orbit · Scroll or +/− to zoom", 15)
	_label(toolbar, "Recovered scene viewer. Gameplay and shader equivalence remain under verification.", 15)

func _label(parent: Node, text: String, size: int) -> Label:
	var label := Label.new()
	label.text = text
	label.add_theme_font_size_override("font_size", size)
	parent.add_child(label)
	return label

func _button(parent: Node, text: String, callback: Callable) -> Button:
	var button := Button.new()
	button.text = text
	button.custom_minimum_size.y = 44.0
	button.pressed.connect(callback)
	parent.add_child(button)
	return button

func _refresh_catalog() -> void:
	scene_picker.clear()
	scene_paths.clear()
	var catalog := FileAccess.open("res://evidence/scene_catalog.json", FileAccess.READ)
	if catalog == null:
		catalog = FileAccess.open("res://scene_catalog.json", FileAccess.READ)
	if catalog != null:
		var parsed: Variant = JSON.parse_string(catalog.get_as_text())
		if parsed is Array:
			for item in parsed:
				if item is Dictionary and ResourceLoader.exists(str(item.get("path", ""))):
					scene_paths.append(str(item["path"]))
					scene_picker.add_item(str(item.get("name", item["path"])))
	if scene_paths.is_empty():
		var directory := DirAccess.open("res://scenes")
		if directory != null:
			var names := directory.get_files()
			names.sort()
			for file in names:
				if file.ends_with(".tscn"):
					scene_paths.append("res://scenes/" + file)
					scene_picker.add_item(file.get_basename())
	if scene_paths.is_empty():
		scene_picker.add_item("No reconstructed scene available")
		scene_picker.disabled = true

func _sign_in() -> void:
	if not session.login(username.text, password.text):
		message.text = session.last_error
		return
	password.text = ""
	login_panel.hide()
	inspection_panel.show()
	if not scene_paths.is_empty():
		_select_scene(maxi(scene_picker.selected, 0))
	else:
		status.text = "No recovered scene is included in this build."

func _sign_out() -> void:
	session.logout()
	_clear_source()
	inspection_panel.hide()
	login_panel.show()
	message.text = "Signed out. Development account: admin / admin"

func _clear_source() -> void:
	if is_instance_valid(source_scene):
		source_root.remove_child(source_scene)
		source_scene.queue_free()
		source_scene = null

func _select_scene(index: int) -> void:
	if not session.is_authenticated() or index < 0 or index >= scene_paths.size():
		return
	_clear_source()
	var packed := load(scene_paths[index]) as PackedScene
	if packed == null:
		status.text = "Scene could not be loaded: " + scene_paths[index].get_file()
		return
	source_scene = packed.instantiate() as Node3D
	if source_scene == null:
		status.text = "Recovered scene does not have a 3D root."
		return
	source_root.add_child(source_scene)
	status.text = scene_picker.get_item_text(index) + " · Original hierarchy and recovered assets"
	_frame_source()
	print("MYTHOS_SOURCE_LOADED: ", scene_paths[index])

func _frame_source(whole_scene: bool = false) -> void:
	if not is_instance_valid(source_scene):
		return
	var focus: Node3D = source_scene
	if not whole_scene:
		# This authored node was identified in the recovered source graph.
		# Choosing it changes the inspection observer only, never scene data.
		for candidate in source_scene.find_children("*", "Node3D", true, false):
			if candidate.get_meta("unity_key", "") == "1fffefd1ef_69":
				focus = candidate as Node3D
				break
	var meshes := focus.find_children("*", "MeshInstance3D", true, false)
	if not whole_scene and source_scene.has_meta("uga_source_sha256"):
		var archive_meshes: Array[Node] = []
		for placement in source_scene.find_children("*", "Node3D", true, false):
			if placement.has_meta("uga_index"):
				archive_meshes.append_array(placement.find_children("*", "MeshInstance3D", true, false))
		if not archive_meshes.is_empty():
			meshes = archive_meshes
	var has_bounds := false
	var bounds := AABB()
	for item in meshes:
		var mesh := item as MeshInstance3D
		if mesh.mesh == null or not mesh.is_visible_in_tree():
			continue
		var item_bounds: AABB = mesh.global_transform * mesh.get_aabb()
		if not has_bounds:
			bounds = item_bounds
			has_bounds = true
		else:
			bounds = bounds.merge(item_bounds)
	if has_bounds:
		scene_center = bounds.get_center()
		radius = maxf(bounds.size.length() * 0.85, 1.0)
	yaw = 0.5
	pitch = -0.35
	_update_camera()

func _update_camera() -> void:
	if observer == null:
		return
	observer.position = scene_center + Vector3(sin(yaw) * cos(pitch), -sin(pitch), cos(yaw) * cos(pitch)) * radius
	observer.look_at(scene_center, Vector3.UP)

func _zoom(factor: float) -> void:
	radius = clampf(radius * factor, 0.1, 15000.0)
	_update_camera()

func _unhandled_input(event: InputEvent) -> void:
	if not session.is_authenticated():
		return
	if event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_LEFT or event.button_index == MOUSE_BUTTON_RIGHT:
			_orbiting = event.pressed
		elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_UP:
			_zoom(1.0 / 1.12)
		elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			_zoom(1.12)
	elif event is InputEventMouseMotion and _orbiting:
		_orbit(event.relative)
	elif event is InputEventScreenDrag:
		_orbit(event.relative)

func _orbit(relative: Vector2) -> void:
	yaw -= relative.x * 0.005
	pitch = clampf(pitch + relative.y * 0.005, -1.5, 1.5)
	_update_camera()
