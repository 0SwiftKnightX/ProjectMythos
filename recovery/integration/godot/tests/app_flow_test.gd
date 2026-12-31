extends SceneTree

var failures: Array[String] = []

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var scene := load("res://app/Main.tscn") as PackedScene
	var app = scene.instantiate()
	root.add_child(app)
	await process_frame
	_check(app.login_panel.visible, "The application must begin at the local login.")
	_check(not app.inspection_panel.visible, "Inspection must not be active before login.")
	_check(app.source_root.get_child_count() == 0, "No recovered scene should run before login.")
	app.username.text = "admin"
	app.password.text = "wrong"
	app._sign_in()
	_check(app.login_panel.visible and app.source_root.get_child_count() == 0, "Invalid credentials must keep the scene closed.")
	_check(app.scene_paths.size() > 0, "A converted source scene must actually be included.")
	app.password.text = "admin"
	app._sign_in()
	await process_frame
	_check(app.session.is_authenticated(), "The requested offline development account must open the application.")
	_check(app.password.text.is_empty(), "The password field must clear after login.")
	_check(app.source_root.get_child_count() == 1, "Login must instantiate a recovered source scene.")
	_check(app.inspection_panel.visible and not app.login_panel.visible, "The recovered scene controls must become visible.")
	var source_nodes := 0
	if is_instance_valid(app.source_scene):
		source_nodes = app.source_scene.find_children("*", "Node", true, false).size()
		_check(source_nodes > 0, "The reconstructed scene must contain actual source nodes.")
		_check(app.radius > 0.0, "The inspection camera must frame the recovered scene bounds.")
	app._sign_out()
	await process_frame
	_check(app.source_root.get_child_count() == 0, "Logout must remove the source scene.")
	_check(app.login_panel.visible and not app.inspection_panel.visible, "Logout must restore the login screen.")
	var report := {"failures": failures, "scene_count":app.scene_paths.size(),"instantiated_descendants":source_nodes,"scope":"Offline local login and recovered scene loading; not gameplay parity."}
	print("MYTHOS_APP_FLOW_RESULT: ", JSON.stringify(report))
	app.queue_free()
	await process_frame
	quit(0 if failures.is_empty() else 1)

func _check(condition: bool, failure: String) -> void:
	if not condition:
		failures.append(failure)
