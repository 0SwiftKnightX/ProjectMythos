extends SceneTree
## Build only serialized source geometry/hierarchy. No original MonoBehaviour is simulated.
var scene_name: String = "GizmoBuildHomeMountain"
var doc: Dictionary
var mesh_resources: Dictionary = {}
var materials: Dictionary = {}
var source_nodes: Dictionary = {}
var report: Dictionary
var source_ambient := Vector3.ZERO
var source_light := Vector3.ZERO
var source_light_direction := Vector3.ZERO

func _init() -> void:
	for arg in OS.get_cmdline_user_args():
		if arg.begins_with("--scene="):
			scene_name = arg.trim_prefix("--scene=")
	call_deferred("build")

func array_vec3(v: Array) -> Vector3:
	return Vector3(v[0], v[1], v[2])

func reflected(v: Array) -> Vector3:
	return Vector3(-v[0], v[1], v[2])

func source_transform(n: Dictionary) -> Transform3D:
	var q: Array = n.rotation
	return Transform3D(Basis(Quaternion(q[0], -q[1], -q[2], q[3])) * Basis.from_scale(array_vec3(n.scale)), reflected(n.position))

func color_vec3(c: Dictionary) -> Vector3:
	return Vector3(c.r, c.g, c.b)

func read_json(path: String) -> Dictionary:
	var result = JSON.parse_string(FileAccess.get_file_as_string(path))
	assert(result is Dictionary, "Invalid source JSON " + path)
	return result

func build_mesh(k: String, entry: Dictionary) -> ArrayMesh:
	var data := read_json(entry.resource)
	var mesh := ArrayMesh.new()
	mesh.resource_name = str(data.name)
	var vertices := PackedVector3Array()
	for v in data.m_Vertices:
		vertices.append(reflected(v))
	var normals := PackedVector3Array()
	if data.m_Normals != null:
		for n in data.m_Normals:
			normals.append(reflected(n))
	var colors := PackedColorArray()
	if data.m_Colors != null:
		for c in data.m_Colors:
			colors.append(Color(c[0], c[1], c[2], c[3]))
	var uv := PackedVector2Array()
	if data.m_UV0 != null:
		for v in data.m_UV0:
			uv.append(Vector2(v[0], 1.0 - v[1]))
	var uv2 := PackedVector2Array()
	if data.m_UV1 != null:
		for v in data.m_UV1:
			uv2.append(Vector2(v[0], 1.0 - v[1]))
	for triangles in data.triangles:
		var arrays := []
		arrays.resize(Mesh.ARRAY_MAX)
		arrays[Mesh.ARRAY_VERTEX] = vertices
		if not normals.is_empty(): arrays[Mesh.ARRAY_NORMAL] = normals
		if not colors.is_empty(): arrays[Mesh.ARRAY_COLOR] = colors
		if not uv.is_empty(): arrays[Mesh.ARRAY_TEX_UV] = uv
		if not uv2.is_empty(): arrays[Mesh.ARRAY_TEX_UV2] = uv2
		var indices := PackedInt32Array()
		for triangle in triangles:
			for index in triangle:
				indices.append(int(index))
		assert(indices.size() > 0, "Empty authored submesh " + k)
		arrays[Mesh.ARRAY_INDEX] = indices
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	var path := "res://generated/" + scene_name + "/" + k + ".res"
	assert(ResourceSaver.save(mesh, path) == OK, "Mesh save failed: " + path)
	mesh.take_over_path(path)
	report.meshes[k] = {"vertices": vertices.size(), "surfaces": mesh.get_surface_count(), "source_channels": entry.channels, "bindpose_count": entry.bindpose_count, "resource": path, "generated_normals": false, "tangent_mapping": "not used by supported shader families; source values retained in JSON"}
	return mesh

func shader_body(family: String, keys: Array, f: Dictionary) -> String:
	var cull := "cull_back"
	if int(f.get("_Cull", 2)) == 0: cull = "cull_disabled"
	elif int(f.get("_Cull", 2)) == 1: cull = "cull_front"
	var mode := "unshaded, " + cull
	if family == "uGen/FX_PanHorz": mode = "unshaded, " + cull + ", blend_mix, depth_draw_never"
	elif int(f.get("_ZWrite", 1)) == 0: mode += ", depth_draw_never"
	if int(f.get("_SrcBlend",1))==5 and int(f.get("_DstBlend",0))==1: mode += ", blend_add"
	var code := "shader_type spatial;\nrender_mode " + mode + ";\n"
	code += "uniform vec4 color_value = vec4(1.0);\nuniform vec4 specular_color = vec4(0.0);\nuniform vec4 emission_color = vec4(0.0);\nuniform vec4 tint_color = vec4(1.0);\nuniform float gloss = 20.0;\nuniform float cutoff = 0.5;\nuniform float speed = 1.0;\nuniform vec3 source_ambient;\nuniform vec3 source_light;\nuniform vec3 source_light_direction;\n"
	for name in ["main", "occlusion", "mask", "emission"]:
		code += "uniform sampler2D " + name + "_tex : source_color, hint_default_white, repeat_enable;\nuniform vec4 " + name + "_st = vec4(1.0,1.0,0.0,0.0);\n"
	code += "varying flat vec3 vertex_diffuse;\nvarying flat vec3 vertex_specular;\nvarying vec4 vertex_color;\n"
	code += "vec2 unity_uv(vec2 uv,vec4 st){vec2 u=vec2(uv.x,1.0-uv.y)*st.xy+st.zw;return vec2(u.x,1.0-u.y);}\n"
	code += "void vertex(){vertex_color=COLOR;vec3 n=normalize(MODEL_NORMAL_MATRIX*NORMAL);vec3 world=(MODEL_MATRIX*vec4(VERTEX,1.0)).xyz;vec3 l=source_light_direction;vertex_diffuse=max(dot(n,l),0.0)*source_light;vec3 h=normalize(normalize(CAMERA_POSITION_WORLD-world)+l);vertex_specular=pow(max(dot(n,h),0.0),gloss)*source_light*specular_color.rgb;}\nvoid fragment(){\n"
	if family in ["Simple", "SimpleEnvironment"]:
		code += "vec4 tex=vec4(1.0);\n"
		if "_UG_TEXTURE" in keys: code += "tex=texture(main_tex,unity_uv(UV,main_st));\n"
		if "_UG_ALPHATEST_ON" in keys: code += "if(tex.a<0.5){discard;}\n"
		code += "vec3 ambient=source_ambient*2.0;\n"
		if "_UG_OCCLUSION" in keys: code += "ambient*=texture(occlusion_tex,unity_uv(UV,main_st)).g;\n"
		code += "vec3 result=(ambient+vertex_diffuse)*color_value.rgb*tex.rgb;\n"
		if "_UG_SPECULAR" in keys: code += "result+=vertex_specular;\n"
		if "_UG_EMISSION" in keys: code += "result+=emission_color.rgb;\n"
		code += "ALBEDO=result;\n"
		if int(f.get("_SrcBlend",1))==5 and int(f.get("_DstBlend",0))==10: code += "ALPHA=tex.a*color_value.a;\n"
	elif family == "uGen/Unlit_Texture": code += "ALBEDO=texture(main_tex,unity_uv(UV,main_st)).rgb*color_value.rgb*1.5;\n"
	elif family == "uGen/Unlit_Cutout": code += "vec4 tex=texture(main_tex,unity_uv(UV,main_st));if((tex.a+cutoff)*cutoff<0.5){discard;} ALBEDO=tex.rgb*color_value.rgb*vertex_color.rgb*1.5;\n"
	elif family == "Unlit/Color": code += "ALBEDO=color_value.rgb;\n"
	elif family == "uGen/SimpleRedMask": code += "vec2 u=unity_uv(UV,main_st);vec3 base=texture(main_tex,u).rgb;float mask=texture(mask_tex,u).r;vec3 dyed=mix(base,color_value.rgb,mask);float ao=texture(occlusion_tex,u).r;ALBEDO=dyed*(source_ambient*2.0*ao+vertex_diffuse);\n"
	elif family == "uGen/UVScrollHorz_EmissiveOpaque": code += "vec2 original=vec2(UV.x,1.0-UV.y)-vec2(speed)*TIME;vec2 unflipped=vec2(original.x,1.0-original.y);vec3 tex=texture(main_tex,unity_uv(unflipped,main_st)).rgb;vec3 emission=texture(emission_tex,unity_uv(unflipped,emission_st)).rgb*emission_color.rgb;ALBEDO=(source_ambient*2.0+vertex_diffuse)*tex*color_value.rgb+emission;\n"
	elif family == "Shader Forge/UVScrollHorz_Unlit": code += "vec2 u=unity_uv(UV,main_st);u.x-=TIME*speed;ALBEDO=texture(main_tex,u).rgb*tint_color.rgb*(source_ambient*2.0+vertex_diffuse);\n"
	elif family == "Mobile/Particles/Additive": code += "vec4 tex=texture(main_tex,unity_uv(UV,main_st))*clamp(vertex_color,vec4(0.0),vec4(1.0));ALBEDO=tex.rgb;ALPHA=tex.a;\n"
	elif family == "Legacy Shaders/Particles/Additive": code += "vec4 tex=2.0*vertex_color*tint_color*texture(main_tex,unity_uv(UV,main_st));ALBEDO=tex.rgb;ALPHA=clamp(tex.a,0.0,1.0);\n"
	elif family == "uGen/FX_PanHorz": code += "vec2 offset=vec2(TIME/(speed*30.0),0.0);vec2 flipped=UV+offset;vec4 tex=texture(main_tex,unity_uv(flipped,main_st))*vertex_color*tint_color;ALBEDO=tex.rgb*2.0;ALPHA=tex.a;\n"
	else: code += "discard; // Unsupported source shader explicitly excluded from display.\n"
	return code + "}\n"

func make_material(k: String, m: Dictionary) -> ShaderMaterial:
	var sd: Dictionary = doc.shaders[m.shader]
	var family: String = sd.name
	var mat := ShaderMaterial.new()
	mat.resource_name = m.name
	var shader_tree := read_json(sd.tree)
	var defaults: Array = shader_tree.m_ParsedForm.m_PropInfo.m_Props
	var floats: Dictionary = m.floats.duplicate()
	var colors: Dictionary = m.colors.duplicate()
	for p in defaults:
		if int(p.m_Type) == 2 and not floats.has(p.m_Name): floats[p.m_Name] = p["m_DefValue[0]"]
		elif int(p.m_Type) in [0,1] and not colors.has(p.m_Name): colors[p.m_Name] = {"r":p["m_DefValue[0]"],"g":p["m_DefValue[1]"],"b":p["m_DefValue[2]"],"a":p["m_DefValue[3]"]}
	var original_state: Dictionary=shader_tree.m_ParsedForm.m_SubShaders[0].m_Passes[0].m_State
	for pair in [["_Cull",original_state.culling],["_ZWrite",original_state.zWrite],["_SrcBlend",original_state.rtBlend0.srcBlend],["_DstBlend",original_state.rtBlend0.destBlend]]:
		var parameter: Dictionary=pair[1]
		floats[pair[0]]=floats.get(parameter.name,parameter.val) if parameter.name!="<noninit>" else parameter.val
	var shader := Shader.new()
	shader.code = shader_body(family, m.keywords, floats)
	var shader_path := "res://generated/" + scene_name + "/" + k + ".gdshader"
	assert(ResourceSaver.save(shader, shader_path) == OK)
	shader.take_over_path(shader_path)
	mat.shader = shader
	var color_map := {"_Color":"color_value", "_SpecColor":"specular_color", "_EmissionColor":"emission_color", "_TintColor":"tint_color", "_Tint":"tint_color"}
	for prop in color_map:
		if colors.has(prop):
			var c: Dictionary = colors[prop]
			mat.set_shader_parameter(color_map[prop], Vector4(c.r,c.g,c.b,c.a))
	for prop in {"_Gloss":"gloss", "_Cutoff":"cutoff", "_Speed":"speed"}:
		if floats.has(prop): mat.set_shader_parameter({"_Gloss":"gloss", "_Cutoff":"cutoff", "_Speed":"speed"}[prop], floats[prop])
	mat.set_shader_parameter("source_ambient", source_ambient)
	mat.set_shader_parameter("source_light", source_light)
	mat.set_shader_parameter("source_light_direction", source_light_direction)
	var tex_map := {"_MainTex":"main", "_OcclusionMap":"occlusion", "_Mask":"mask", "_Emission":"emission"}
	if family == "uGen/Unlit_Cutout": tex_map = {"_Texture":"main"}
	elif family == "uGen/SimpleRedMask": tex_map = {"_Diffuse":"main", "_Mask":"mask", "_AmbientOcclusion":"occlusion"}
	elif family == "Shader Forge/UVScrollHorz_Unlit": tex_map = {"_TilingMaterial":"main"}
	elif family == "uGen/UVScrollHorz_EmissiveOpaque": tex_map = {"_TilingMaterial":"main", "_Emission":"emission"}
	var bindings: Dictionary = {}
	for prop in tex_map:
		if not m.textures.has(prop): continue
		var t: Dictionary = m.textures[prop]
		var binding: String = tex_map[prop]
		mat.set_shader_parameter(binding+"_st", Vector4(t.scale.x,t.scale.y,t.offset.x,t.offset.y))
		if t.path != null:
			var resource = load(t.path)
			assert(resource is Texture2D, "Missing source texture " + str(t.path))
			mat.set_shader_parameter(binding+"_tex", resource)
		bindings[prop] = t
	var supported := family in ["Simple", "SimpleEnvironment", "uGen/Unlit_Texture", "uGen/Unlit_Cutout", "Unlit/Color", "uGen/SimpleRedMask", "uGen/UVScrollHorz_EmissiveOpaque", "uGen/FX_PanHorz", "Shader Forge/UVScrollHorz_Unlit", "Mobile/Particles/Additive", "Legacy Shaders/Particles/Additive"]
	var path := "res://generated/" + scene_name + "/material_" + k + ".res"
	assert(ResourceSaver.save(mat,path) == OK)
	mat.take_over_path(path)
	report.materials[k] = {"source_shader":family,"resource":path,"texture_bindings":bindings,"display_status":"source formula mapped; pipeline parity pending" if supported else "excluded: unsupported shader", "keyword_variant":m.keywords,"source_render_state":original_state}
	return mat

func build() -> void:
	doc = read_json("res://source_data/"+scene_name+"/scene.json")
	DirAccess.make_dir_recursive_absolute("res://generated/"+scene_name)
	report = {"scene":scene_name,"source_bundle":doc.source_bundle,"basis":doc.basis,"meshes":{},"materials":{},"nodes":[],"unsupported_components":doc.unsupported_components,"limitations":["Unity shadow-map sampling and cascade fade are not yet ported; source shader direct/ambient terms are inspected without shadow attenuation.","Unity pipeline global color-space/ambient conventions require source-runtime comparison. Shader formulas and material values are source derived.","MonoBehaviour, particles, trails, line renderers, animation and original UI are preserved as serialized evidence only.","Collider shapes are serialized as disabled inspection geometry; PhysX collision matrix, material combination and gameplay are not implemented.","Original texture mip chains, sampling precision and source render queue equivalence remain unverified; PNG retains decoded base pixels. Original sampler descriptors are retained.","No default placeholder material is used. Unsupported source shaders discard their pixels and are listed explicitly."]}
	if doc.has("world_archive"):
		var background_name: String=doc.world_archive.metadata.scene
		var background_data:=read_json("res://source_data/"+background_name+"/scene.json")
		doc.render_settings=background_data.render_settings
		doc.light_data=background_data.light_data
		report.world_archive={"source":doc.world_archive.source,"sha256":doc.world_archive.source_sha256,"voxel_count":doc.world_archive.voxel_count,"background_scene":background_name,"transform_evidence":"native spawn0x17799e4 calls DeserializeFast then set_localPosition and set_localRotation; prefab localScale preserved"}
	if not doc.render_settings.is_empty(): source_ambient = color_vec3(doc.render_settings[0].m_AmbientSkyColor)
	if not doc.light_data.is_empty():
		var light: Dictionary = doc.light_data[0]
		var ld: Dictionary = light.serialized.lightData
		source_light = color_vec3(ld.Color)*float(ld.Intensity)
		var q: Array = light.rotation
		var unity_forward := Basis(Quaternion(q[0],q[1],q[2],q[3]))*Vector3(0,0,1)
		source_light_direction = Vector3(unity_forward.x,-unity_forward.y,-unity_forward.z)
	for k in doc.meshes: mesh_resources[k] = build_mesh(k, doc.meshes[k])
	for k in doc.materials: materials[k] = make_material(k, doc.materials[k])
	var root := Node3D.new()
	root.name = scene_name
	root.set_meta("source_bundle", doc.source_bundle)
	root.set_meta("inspection_only", true)
	for n in doc.nodes:
		var node := Node3D.new()
		node.name = str(n.name).validate_node_name()+"__"+str(n.path_id)
		node.transform = source_transform(n)
		node.visible = bool(n.active)
		node.set_meta("unity_key", n.key)
		node.set_meta("unity_name", n.name)
		node.set_meta("unity_layer", n.layer)
		node.set_meta("unity_path_id", n.path_id)
		node.set_meta("unity_components", n.components)
		source_nodes[n.key] = node
	for n in doc.nodes:
		var node: Node3D = source_nodes[n.key]
		if n.parent == null: root.add_child(node)
		else:
			assert(source_nodes.has(n.parent), "Missing authored parent " + str(n.parent))
			source_nodes[n.parent].add_child(node)
	for n in doc.nodes:
		var node: Node3D = source_nodes[n.key]
		node.owner = root
		for r in n.renderers:
			if r.mesh == null: continue
			var mi := MeshInstance3D.new()
			mi.name = "UnityMeshRenderer_"+r.key
			mi.mesh = mesh_resources[r.mesh]
			mi.visible = bool(r.enabled)
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			mi.set_meta("unity_key",r.key)
			mi.set_meta("source_mesh_key",r.mesh)
			mi.set_meta("source_material_keys",r.materials)
			for i in range(mini(r.materials.size(), mi.mesh.get_surface_count())):
				if r.materials[i] != null: mi.set_surface_override_material(i,materials[r.materials[i]])
			node.add_child(mi);mi.owner=root
		for c in n.colliders:
			var body := StaticBody3D.new()
			body.name = "SerializedCollider_"+c.key
			body.collision_layer = 0;body.collision_mask = 0
			body.set_meta("source_collider",c)
			var shape_node := CollisionShape3D.new()
			shape_node.name = "SourceShape"
			shape_node.disabled = true
			if c.type == "BoxCollider":
				var box := BoxShape3D.new();box.size=array_vec3(c.size);shape_node.shape=box;shape_node.position=reflected(c.center)
			elif c.mesh != null:
				var source_mesh: ArrayMesh=mesh_resources[c.mesh]
				if c.convex: shape_node.shape=source_mesh.create_convex_shape(false,false)
				else: shape_node.shape=source_mesh.create_trimesh_shape()
			node.add_child(body);body.owner=root;body.add_child(shape_node);shape_node.owner=root
		report.nodes.append({"key":n.key,"path":str(root.get_path_to(node)),"parent":n.parent,"transform":n,"renderers":n.renderers.size()})
	if doc.has("world_archive"):
		var template_container: Node3D=root
		root=Node3D.new();root.name=scene_name
		root.set_meta("inspection_only",true)
		root.set_meta("uga_source_sha256",doc.world_archive.source_sha256)
		var background_path: String="res://scenes/"+str(doc.world_archive.metadata.scene)+".tscn"
		var background: Node3D=load(background_path).instantiate()
		background.name="AuthoredEnvironment";root.add_child(background);background.owner=root
		var prefab_scenes: Dictionary={}
		var template_manifest: Dictionary={}
		for typ in doc.prefab_roots:
			var key: String=doc.prefab_roots[typ]
			var template: Node3D=source_nodes[key]
			var original_owner: Node=template.owner
			set_owners(template,template)
			var prefab:=PackedScene.new();assert(prefab.pack(template)==OK)
			var prefab_path: String="res://generated/"+scene_name+"/prefab_"+str(typ)+".scn"
			assert(ResourceSaver.save(prefab,prefab_path)==OK);prefab.take_over_path(prefab_path)
			prefab_scenes[typ]=prefab
			template_manifest[typ]={"source_root_key":key,"resource":prefab_path,"source_scale":[template.scale.x,template.scale.y,template.scale.z]}
			template.owner=original_owner
		for voxel in doc.world_archive.voxels:
			var typ: String=str(int(voxel.voxel_type))
			var instance: Node3D=prefab_scenes[typ].instantiate()
			instance.name="Voxel_"+str(int(voxel.index))+"_type_"+typ
			var original_scale: Vector3=instance.scale
			var q: Array=voxel.rotation_quaternion_xyzw
			instance.transform=Transform3D(Basis(Quaternion(q[0],-q[1],-q[2],q[3]))*Basis.from_scale(original_scale),reflected(voxel.grid_position))
			instance.set_meta("uga_index",int(voxel.index));instance.set_meta("uga_voxel_type",int(voxel.voxel_type))
			instance.set_meta("uga_dye_id",int(voxel.dye_id));instance.set_meta("uga_packed_rotation",int(voxel.packed_rotation))
			root.add_child(instance);instance.owner=root
		report.world_archive.prefabs=template_manifest
		report.world_archive.instantiated_voxels=doc.world_archive.voxels.size()
		template_container.free()
	var packed := PackedScene.new()
	assert(packed.pack(root) == OK)
	var binary_scene_path := "res://generated/"+scene_name+"/source_scene.scn"
	assert(ResourceSaver.save(packed,binary_scene_path) == OK)
	var wrapper := FileAccess.open("res://scenes/"+scene_name+".tscn",FileAccess.WRITE)
	wrapper.store_string('[gd_scene load_steps=2 format=3]\n\n[ext_resource type="PackedScene" path="'+binary_scene_path+'" id="1"]\n\n[node name="'+scene_name+'" instance=ExtResource("1")]\n')
	wrapper.close()
	var out := FileAccess.open("res://evidence/scenes/"+scene_name+".json",FileAccess.WRITE)
	out.store_string(JSON.stringify(report,"\t"));out.close()
	var catalog: Array = JSON.parse_string(FileAccess.get_file_as_string("res://scene_catalog.json")) if FileAccess.file_exists("res://scene_catalog.json") else []
	var published: Array=[]
	for entry in catalog:
		if str(entry.name)!=scene_name: published.append(entry)
	published.append({"name":scene_name,"path":"res://scenes/"+scene_name+".tscn"})
	published.sort_custom(func(a: Dictionary,b: Dictionary)->bool:
		if a.name=="GizmoBuildHomeMountain":return true
		if b.name=="GizmoBuildHomeMountain":return false
		return str(a.name)<str(b.name))
	var catalog_file:=FileAccess.open("res://scene_catalog.json",FileAccess.WRITE)
	catalog_file.store_string(JSON.stringify(published,"\t"));catalog_file.close()
	print("RECOVERED_SCENE_BUILT ",scene_name," nodes=",source_nodes.size()," meshes=",mesh_resources.size()," materials=",materials.size())
	root.free()
	quit(0)

func set_owners(node: Node, owner_root: Node) -> void:
	for child in node.get_children():
		child.owner=owner_root
		set_owners(child,owner_root)
