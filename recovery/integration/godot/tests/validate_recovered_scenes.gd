extends SceneTree
var failures: Array[String]=[]
var evidence: Dictionary={"engine":Engine.get_version_info().string,"scenes":[],"archives":[],"failures":[]}
func _init()->void:call_deferred("run")
func check(ok:bool,message:String)->void:
	if not ok:failures.append(message);push_error(message)
func jd(path:String)->Dictionary:return JSON.parse_string(FileAccess.get_file_as_string(path))
func raw_rotate(q:Array,v:Vector3)->Vector3:
	var a:=Vector3(q[0],q[1],q[2])
	return v+2.0*float(q[3])*a.cross(v)+2.0*a.cross(a.cross(v))
func reflect(v:Vector3)->Vector3:return Vector3(-v.x,v.y,v.z)
func basis_for(n:Dictionary)->Basis:
	var s:Array=n.scale
	return Basis(reflect(raw_rotate(n.rotation,Vector3(-s[0],0,0))),reflect(raw_rotate(n.rotation,Vector3(0,s[1],0))),reflect(raw_rotate(n.rotation,Vector3(0,0,s[2]))))
func gather(node:Node,map:Dictionary)->void:
	if node.has_meta("unity_key"):map[str(node.get_meta("unity_key"))]=node
	for c in node.get_children():gather(c,map)
func run()->void:
	var catalog:Array=JSON.parse_string(FileAccess.get_file_as_string("res://scene_catalog.json"))
	for e in catalog:
		var source:=jd("res://source_data/"+str(e.name)+"/scene.json")
		var packed=load(e.path)
		check(packed is PackedScene,"Failed load "+str(e.name))
		if not packed is PackedScene:continue
		var scene:Node3D=packed.instantiate()
		root.add_child(scene)
		if source.has("world_archive"):
			validate_archive(source,scene)
			scene.queue_free();await process_frame
			scene=Node3D.new();root.add_child(scene)
			for typ in source.prefab_roots:
				var prefab: Node3D=load("res://generated/"+str(e.name)+"/prefab_"+str(typ)+".scn").instantiate()
				scene.add_child(prefab)
		var map:Dictionary={};gather(scene,map)
		var renderers:=0;var surfaces:=0;var verts:=0;var indices_checked:=0;var max_error:=0.0
		for n in source.nodes:
			check(map.has(n.key),"Missing GameObject "+str(n.key))
			if not map.has(n.key):continue
			var node:Node3D=map[n.key];var expected:=basis_for(n)
			for col in range(3):
				var err:float=(node.basis[col]-expected[col]).length();max_error=maxf(max_error,err)
				check(err<0.0001,"Basis mismatch "+str(n.key))
			var p:Array=n.position
			check(node.position.distance_to(Vector3(-p[0],p[1],p[2]))<0.0001,"Position mismatch "+str(n.key))
			check(node.visible==bool(n.active),"Active flag mismatch "+str(n.key))
			check(node.get_parent()==(scene if n.parent==null else map[n.parent]),"Parent mismatch "+str(n.key))
			for r in n.renderers:
				if r.mesh==null:continue
				renderers+=1;check(map.has(r.key),"Missing renderer "+str(r.key))
				if not map.has(r.key):continue
				var mi:MeshInstance3D=map[r.key];var ms:=jd(source.meshes[r.mesh].resource)
				check(mi.visible==bool(r.enabled),"Renderer enabled mismatch "+str(r.key))
				check(mi.get_meta("source_mesh_key")==r.mesh,"Mesh binding mismatch "+str(r.key))
				check(mi.mesh.get_surface_count()==ms.triangles.size(),"Submesh count mismatch "+str(r.key))
				for si in range(mi.mesh.get_surface_count()):
					surfaces+=1;var arrays:Array=mi.mesh.surface_get_arrays(si);var vs:PackedVector3Array=arrays[Mesh.ARRAY_VERTEX]
					check(vs.size()==ms.m_Vertices.size(),"Vertex count mismatch "+str(r.key))
					for vi in range(vs.size()):
						var v:Array=ms.m_Vertices[vi];check(vs[vi].distance_to(Vector3(-v[0],v[1],v[2]))<0.0001,"Vertex mismatch "+str(r.key));verts+=1
					var idx:PackedInt32Array=arrays[Mesh.ARRAY_INDEX];var ex:Array=[]
					for t in ms.triangles[si]:ex.append_array(t)
					check(idx.size()==ex.size(),"Index count mismatch "+str(r.key))
					for ii in range(idx.size()):check(idx[ii]==int(ex[ii]),"Index order mismatch "+str(r.key));indices_checked+=1
					check(si<r.materials.size(),"Material slot count mismatch "+str(r.key))
					if si<r.materials.size() and r.materials[si]!=null:
						var mat:Material=mi.get_surface_override_material(si)
						check(mat!=null and mat.resource_path.ends_with(str(r.materials[si])+".res"),"Material slot mismatch "+str(r.key))
		var bounds:AABB;var first:=true
		for node in map.values():
			if node is MeshInstance3D and node.mesh!=null and node.is_visible_in_tree():
				var box:AABB=node.global_transform*node.get_aabb()
				if first:bounds=box;first=false
				else:bounds=bounds.merge(box)
		evidence.scenes.append({"name":e.name,"authored_gameobjects":source.nodes.size(),"renderers_with_mesh":renderers,"surface_bindings":surfaces,"vertex_instance_values_checked":verts,"triangle_indices_checked":indices_checked,"basis_max_error":max_error,"bounds":{"position":[bounds.position.x,bounds.position.y,bounds.position.z],"size":[bounds.size.x,bounds.size.y,bounds.size.z]},"scope":"saved hierarchy, transforms, activity flags, source vertex positions, triangle ordering, mesh/material PPtr slots"})
		scene.queue_free();await process_frame
	evidence.failures=failures;evidence.passed=failures.is_empty()
	var out:=FileAccess.open("res://evidence/scene_validation.json",FileAccess.WRITE);out.store_string(JSON.stringify(evidence,"\t"));out.close()
	print("RECOVERED_SCENE_VALIDATION ","PASS" if failures.is_empty() else "FAIL"," ",JSON.stringify(evidence.scenes))
	quit(0 if failures.is_empty() else 1)

func validate_archive(source: Dictionary, scene: Node3D) -> void:
	var instances: Dictionary={}
	for child in scene.get_children():
		if child.has_meta("uga_index"):instances[int(child.get_meta("uga_index"))]=child
	check(instances.size()==int(source.world_archive.voxel_count),"UGA placement count mismatch")
	var prefab_sources: Dictionary={}
	for n in source.nodes:prefab_sources[n.key]=n
	var max_error:=0.0
	for voxel in source.world_archive.voxels:
		var index:=int(voxel.index)
		check(instances.has(index),"UGA missing index "+str(index))
		if not instances.has(index):continue
		var instance: Node3D=instances[index]
		var typ: String=str(int(voxel.voxel_type))
		var prefab: Dictionary=prefab_sources[source.prefab_roots[typ]]
		var q: Array=voxel.rotation_quaternion_xyzw
		var expected:=basis_for({"rotation":q,"scale":prefab.scale})
		for column in range(3):
			var err: float=(instance.basis[column]-expected[column]).length();max_error=maxf(max_error,err)
			check(err<0.00001,"UGA rotation/scale mismatch index "+str(index))
		var p: Array=voxel.grid_position
		check(instance.position==Vector3(-p[0],p[1],p[2]),"UGA local position mismatch index "+str(index))
		check(int(instance.get_meta("uga_voxel_type"))==int(voxel.voxel_type),"UGA type mismatch")
		check(int(instance.get_meta("uga_dye_id"))==int(voxel.dye_id),"UGA dye mismatch")
		check(instance.scene_file_path.ends_with("/prefab_"+typ+".scn"),"UGA prefab resource mismatch index "+str(index))
	evidence.archives.append({"source":source.world_archive.source,"instances":instances.size(),"prefabs":source.prefab_roots.size(),"maximum_basis_error":max_error,"checked":"native decoded local positions, cardinal rotations, prefab scale, type/PPtr mapping, incoming dye IDs"})
