#!/usr/bin/env python3
"""Convert authored Unity hierarchy through resolved PPtrs; never infer assets from names."""
from pathlib import Path
import sys,json,hashlib,re,argparse,collections,shutil,os
B=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(B/'ci'));sys.path.insert(0,str(B/'deps'))
from audit_unity_references import build_index,resolve
import UnityPy
from UnityPy.helpers import TypeTreeHelper
from UnityPy.helpers.MeshHelper import MeshHandler
TypeTreeHelper.read_typetree_boost=None

def key(sid,pid):return hashlib.sha1(sid.encode()).hexdigest()[:10]+'_'+str(pid)
def v3(d):return [d.get(k,0) for k in 'xyz']
def quat(d):return [d.get(k,0 if k!='w' else 1) for k in 'xyzw']
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--scene',default='GizmoBuildHomeMountain');ap.add_argument('--world',type=Path);ap.add_argument('--project',type=Path,default=B/'integration/godot');a=ap.parse_args()
 world=json.loads(a.world.read_text()) if a.world else None
 if world:a.scene='UGA_'+a.world.stem
 O=B/'output/QuirkAssets';P=a.project.resolve();D=P/'source_data'/a.scene;D.mkdir(parents=True,exist_ok=True)
 docs=[json.loads(p.read_text()) for p in (O/'_manifests').glob('*.json') if not p.name.startswith('last_')]
 docs=[d for d in docs if all(k in d for k in ('rows','sources','refs'))]
 sources,objects,names,sd,od=build_index(docs);assert not sd and not od,(sd,od)
 matches=[d for d in docs if any(('_'+a.scene.lower()+'_') in s['id'].split('/')[0] for s in d['sources'])]
 if not world and len(matches)!=1:raise RuntimeError(f'Expected unique scene source for {a.scene}: {len(matches)}')
 doc=matches[0] if not world else {'sources':[],'rows':[]}
 scene_sids=[s['id'] for s in doc['sources'] if not s['name'].lower().endswith('.sharedassets')]
 bundle_label=doc['sources'][0]['id'].split('/')[0] if not world else 'VoxelLookup/'+world['source']
 prefab_roots={}
 envs={};native={};used={};tree_cache={}
 def native_obj(r):
  sid=r['serialized_file'];label=sid.split('/')[0]
  if label not in envs:
   source=B/'extracted/assets/bin/Data' if label=='player_data' else B/'extracted/assets/aa/Android'/(label+'.bundle')
   env=UnityPy.load(str(source));envs[label]=env
   for obj in env.objects:native[(label+'/'+obj.assets_file.name,obj.path_id)]=obj
  return native[(sid,r['path_id'])]
 def read(r):
  k=(r['serialized_file'],r['path_id'])
  if k not in tree_cache:
   path=r.get('tree');tree_cache[k]=json.loads((O/path).read_text()) if path else native_obj(r).read_typetree()
  return tree_cache[k]
 def deref(sid,p,why=''):
  z=resolve({'source_file':sid,'file_id':p['m_FileID'],'path_id':p['m_PathID']},sources,objects,names)
  if z['status']=='null':return None
  if z['status']!='resolved':raise RuntimeError(f'Unresolved {why}: {z}')
  return objects[(z['target_file'],z['target_path_id'])]
 def reskey(r):return key(r['serialized_file'],r['path_id'])
 def copy_artifact(r):
  if not r:return None
  art=r.get('artifact')
  if not art:return None
  dest=P/'assets'/art;dest.parent.mkdir(parents=True,exist_ok=True)
  if not dest.exists():shutil.copy2(O/art,dest)
  used[reskey(r)]={'source_file':r['serialized_file'],'path_id':str(r['path_id']),'type':r['type'],'resource':'res://assets/'+art,'sha256':hashlib.sha256((O/art).read_bytes()).hexdigest()}
  return 'res://assets/'+art
 meshes={};materials={};shaders={};components=collections.Counter()
 def mesh(r):
  if r is None:return None
  k=reskey(r)
  if k in meshes:return k
  out=D/'meshes'/f'{k}.json';out.parent.mkdir(parents=True,exist_ok=True)
  m=native_obj(r).read();h=MeshHandler(m);h.process()
  arrays={name:getattr(h,name,None) for name in ('m_Vertices','m_Normals','m_Tangents','m_Colors','m_UV0','m_UV1')}
  arrays['triangles']=[list(ts) for ts in h.get_triangles()]
  arrays['bindpose_count']=len(m.m_BindPose or []);arrays['name']=r.get('name','');arrays['vertex_count']=h.m_VertexCount
  out.write_text(json.dumps(arrays,separators=(',',':')))
  meshes[k]={'source_file':r['serialized_file'],'path_id':str(r['path_id']),'resource':f'res://source_data/{a.scene}/meshes/{k}.json','vertex_count':h.m_VertexCount,'submesh_count':len(arrays['triangles']),'channels':{n:len(v or []) for n,v in arrays.items() if n.startswith('m_')},'bindpose_count':arrays['bindpose_count']}
  return k
 def shader(r):
  if r is None:return None
  k=reskey(r)
  if k in shaders:return k
  obj=native_obj(r);d=obj.read();name=d.m_ParsedForm.m_Name if d.m_ParsedForm else d.m_Name
  out=P/'evidence/shaders'/f'{k}.shader.txt';out.parent.mkdir(parents=True,exist_ok=True);out.write_text(d.export())
  tree=obj.read_typetree();(out.parent/(k+'.json')).write_text(json.dumps(tree))
  shaders[k]={'source_file':r['serialized_file'],'path_id':str(r['path_id']),'name':name,'code':'res://evidence/shaders/'+out.name,'tree':'res://evidence/shaders/'+k+'.json'}
  return k
 def material(r):
  if r is None:return None
  k=reskey(r)
  if k in materials:return k
  t=read(r);sid=r['serialized_file'];sh=shader(deref(sid,t['m_Shader'],'material shader'));textures={}
  for name,p in t['m_SavedProperties']['m_TexEnvs']:
   tex=deref(sid,p['m_Texture'],name);textures[name]={'path':copy_artifact(tex),'scale':p['m_Scale'],'offset':p['m_Offset'],'source_type':tex['type'] if tex else None,'source_key':reskey(tex) if tex else None}
   if tex and tex['type']=='Texture2D':
    td=native_obj(tex).read();ts=td.m_TextureSettings
    textures[name]['sampler']={z:getattr(ts,z,None) for z in ('m_FilterMode','m_Aniso','m_MipBias','m_WrapMode','m_WrapU','m_WrapV','m_WrapW')}
    textures[name]['mip_count']=td.m_MipCount;textures[name]['color_space']=td.m_ColorSpace
  materials[k]={'source_file':sid,'path_id':str(r['path_id']),'name':t['m_Name'],'shader':sh,'keywords':t['m_ShaderKeywords'].split(),'textures':textures,'floats':dict(t['m_SavedProperties']['m_Floats']),'colors':dict(t['m_SavedProperties']['m_Colors']),'render_queue':t.get('m_CustomRenderQueue',-1)}
  return k
 if world:
  lookup=json.loads((B/'integration/native/decoded/voxel-prefab-map.json').read_text())['entries']
  lookup={e['voxel_type']:e for e in lookup}
  pending=[]
  for typ in sorted({v['voxel_type'] for v in world['voxels']}):
   e=lookup[typ];r=objects[(e['target_file'],e['target_path_id'])];pending.append(r);prefab_roots[str(typ)]=reskey(r)
  selected={}
  while pending:
   r=pending.pop();rk=(r['serialized_file'],r['path_id'])
   if rk in selected:continue
   selected[rk]=r;t=read(r)
   for p in t['m_Component']:
    c=deref(r['serialized_file'],p['component']);selected[(c['serialized_file'],c['path_id'])]=c
    if c['type'] in ('Transform','RectTransform'):
     for childptr in read(c)['m_Children']:
      child=deref(c['serialized_file'],childptr);go=deref(child['serialized_file'],read(child)['m_GameObject']);pending.append(go)
  doc['rows']=list(selected.values());scene_sids=sorted({r['serialized_file'] for r in selected.values()})
 gos=[(r,read(r),reskey(r)) for r in doc['rows'] if r['type']=='GameObject' and r['serialized_file'] in scene_sids]
 nodes=[];unsupported=[];light_data=[];render_settings=[]
 for r,t,k in gos:
  sid=r['serialized_file'];comps=[deref(sid,p['component']) for p in t['m_Component']];comps=[c for c in comps if c]
  ts=[c for c in comps if c['type'] in ('Transform','RectTransform')];assert len(ts)==1,(r,ts)
  tr=read(ts[0]);father=deref(sid,tr['m_Father']);parent=None
  if father:parent=reskey(deref(father['serialized_file'],read(father)['m_GameObject']))
  n={'key':k,'name':t['m_Name'],'source_file':sid,'path_id':str(r['path_id']),'active':t['m_IsActive'],'layer':t['m_Layer'],'parent':parent,'position':v3(tr['m_LocalPosition']),'rotation':quat(tr['m_LocalRotation']),'scale':v3(tr['m_LocalScale']),'components':[],'renderers':[],'colliders':[]}
  mf=[c for c in comps if c['type']=='MeshFilter'];mesh_ref=deref(sid,read(mf[0])['m_Mesh']) if mf else None
  for c in comps:
   ct=c['type'];ck=reskey(c);components[ct]+=1;n['components'].append({'key':ck,'type':ct,'source_tree':c.get('tree')})
   if ct=='MeshRenderer':
    tt=read(c);n['renderers'].append({'key':ck,'enabled':tt['m_Enabled'],'mesh':mesh(mesh_ref),'materials':[material(deref(sid,p)) for p in tt['m_Materials']],'cast_shadows':tt['m_CastShadows'],'receive_shadows':tt['m_ReceiveShadows'],'lightmap_index':tt['m_LightmapIndex'],'lightmap_scale_offset':tt['m_LightmapTilingOffset']})
   elif ct in ('BoxCollider','MeshCollider'):
    tt=read(c);coll={'key':ck,'type':ct,'enabled':tt.get('m_Enabled',True),'trigger':tt['m_IsTrigger'],'material_source':tt.get('m_Material')}
    if ct=='BoxCollider':coll.update(center=v3(tt['m_Center']),size=v3(tt['m_Size']))
    else:coll.update(mesh=mesh(deref(sid,tt['m_Mesh'])),convex=tt['m_Convex'])
    n['colliders'].append(coll)
   elif ct not in ('Transform','MeshFilter'):
    detail={'node':k,'key':ck,'type':ct,'status':'serialized-only; native behavior not attached'}
    if ct=='MonoBehaviour':
     rec=list((B/'integration/native/decoded/components').glob(ck+'_*')) or list((O/'MonoBehaviourRecovered').glob(ck+'_*'))
     if rec:
      tt=json.loads(rec[0].read_text());detail['class']=rec[0].stem[len(ck)+1:]
      if detail['class']=='SceneLightObject':light_data.append({'node':k,'position':n['position'],'rotation':n['rotation'],'serialized':tt})
      dest=D/'components'/rec[0].name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(rec[0],dest)
      detail['source_tree']=str(dest.relative_to(P));n['components'][-1]['class']=detail.get('class')
    unsupported.append(detail)
  nodes.append(n)
 for r in doc['rows']:
  if r['type']=='RenderSettings':render_settings.append(read(r))
 result={'scene':a.scene,'source_bundle':bundle_label,'basis':{'matrix':[-1,0,0,0,1,0,0,0,1],'position':'(-x,y,z)','quaternion':'(x,-y,-z,w)','uv':'(u,1-v)','triangle_order':'original Unity index order, cyclically equivalent to UnityPy OBJ followed by Godot OBJ importer'},'nodes':nodes,'meshes':meshes,'materials':materials,'shaders':shaders,'assets':used,'unsupported_components':unsupported,'light_data':light_data,'render_settings':render_settings,'component_counts':dict(components)}
 if world:result['world_archive']=world;result['prefab_roots']=prefab_roots
 out=D/'scene.json';out.write_text(json.dumps(result,separators=(',',':')))
 print(json.dumps({'scene':a.scene,'nodes':len(nodes),'meshes':len(meshes),'materials':len(materials),'shaders':len(shaders),'assets':len(used),'unsupported_components':len(unsupported),'description':str(out)},indent=2),flush=True)
 os._exit(0)
if __name__=='__main__':main()
