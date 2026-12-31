extends SceneTree
var requested_scene: String="GizmoBuildHomeMountain"
func _init()->void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--scene="):requested_scene=arg.trim_prefix("--scene=")
	call_deferred("capture")
func capture()->void:
	root.size=Vector2i(1280,720)
	var app=load("res://app/Main.tscn").instantiate()
	root.add_child(app)
	await process_frame
	app.username.text="admin"
	app.password.text="admin"
	app._sign_in()
	assert(app.session.is_authenticated())
	assert(app.source_root.get_child_count()==1)
	for i in range(app.scene_paths.size()):
		if str(app.scene_paths[i]).ends_with("/"+requested_scene+".tscn"):
			app.scene_picker.select(i);app._select_scene(i);break
	for i in range(30):await process_frame
	await RenderingServer.frame_post_draw
	var screenshot:Image=root.get_texture().get_image()
	assert(not screenshot.is_empty(),"Real render was empty")
	assert(screenshot.save_png("res://evidence/"+requested_scene+"_inspection.png")==OK)
	var info={"renderer":RenderingServer.get_video_adapter_name(),"engine":Engine.get_version_info().string,"width":screenshot.get_width(),"height":screenshot.get_height(),"source_scene":requested_scene,"scope":"Actual source geometry/material subset through offline admin login; inspection observer and controls are development tools; full gameplay/visual parity pending."}
	var out=FileAccess.open("res://evidence/"+requested_scene+"_render_capture.json",FileAccess.WRITE);out.store_string(JSON.stringify(info,"\t"));out.close()
	print("RECOVERED_SCENE_CAPTURE ",JSON.stringify(info))
	app.queue_free()
	await process_frame
	quit(0)
