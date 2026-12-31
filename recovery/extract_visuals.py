from pathlib import Path
import sys,json,re,hashlib,collections,time,subprocess,concurrent.futures,faulthandler,os
B=Path(__file__).parent
sys.path.insert(0,str(B/'deps'))
import UnityPy
faulthandler.enable()
R=B/'extracted'; O=B/'output/QuirkAssets'; O.mkdir(parents=True,exist_ok=True)
rows=[]; refs=[]; sources=[]; errors=[]
trees={'GameObject','Transform','RectTransform','MeshFilter','MeshRenderer','SkinnedMeshRenderer','Material','AnimationClip','Animator','Avatar','MonoScript','MonoBehaviour','BoxCollider','MeshCollider','Rigidbody','Sprite','AssetBundle','RenderSettings'}
def safe(s): return re.sub(r'[^A-Za-z0-9_.-]+','_',str(s))[:100] or 'unnamed'
def default(v):
 if isinstance(v,bytes): return {'bytes':len(v),'sha256':hashlib.sha256(v).hexdigest()}
 return v.tolist() if hasattr(v,'tolist') else str(v)
def findrefs(v,path=''):
 if isinstance(v,dict):
  if 'm_FileID' in v and 'm_PathID' in v: yield {'property':path,'file_id':v['m_FileID'],'path_id':v['m_PathID']}
  for k,x in v.items(): yield from findrefs(x,path+'.'+k if path else k)
 elif isinstance(v,list):
  for i,x in enumerate(v): yield from findrefs(x,f'{path}[{i}]')
def process(env,label):
 serials={id(o.assets_file):o.assets_file for o in env.objects}; smap={}
 for af in serials.values():
  fid=label+'/'+safe(af.name); smap[id(af)]=fid
  sources.append({'id':fid,'name':af.name,'externals':[{'path':str(getattr(e,'path',''))} for e in af.externals],'object_count':len(af.objects)})
 for obj in env.objects:
  kind=obj.type.name; fid=smap[id(obj.assets_file)]; key=hashlib.sha1(fid.encode()).hexdigest()[:10]+'_'+str(obj.path_id)
  r={'source':label,'serialized_file':fid,'path_id':obj.path_id,'type':kind,'bytes':obj.byte_size}; folder=O/kind
  (O/'_manifests'/('last_'+label+'.json')).write_text(json.dumps(r))
  try:
   data=None
   if kind in {'Texture2D','Sprite','Mesh','Font','Material','MonoScript','GameObject'}:
    data=obj.read(); r['name']=getattr(data,'m_Name','')
   stem=key+'_'+safe(r.get('name',''))
   if kind in {'Texture2D','Sprite'}:
    folder.mkdir(exist_ok=True); im=data.image; dest=folder/(stem+'.png'); im.save(dest)
    r.update(artifact=str(dest.relative_to(O)),width=im.width,height=im.height)
   elif kind=='Mesh':
    folder.mkdir(exist_ok=True); dest=folder/(stem+'.obj'); dest.write_text(data.export(),encoding='utf-8')
    r.update(artifact=str(dest.relative_to(O)),vertices=getattr(data,'m_VertexCount',None))
   elif kind=='Font' and getattr(data,'m_FontData',None):
    folder.mkdir(exist_ok=True); content=bytes(data.m_FontData); dest=folder/(stem+('.otf' if content[:4]==b'OTTO' else '.ttf')); dest.write_bytes(content); r['artifact']=str(dest.relative_to(O))
   if kind in trees:
    try:
     tree=obj.read_typetree()
     if isinstance(tree,dict) and 'm_Name' in tree:r['name']=tree['m_Name']
     folder.mkdir(exist_ok=True); dest=folder/(stem+'.json'); dest.write_text(json.dumps(tree,default=default,separators=(',',':')),encoding='utf-8'); r['tree']=str(dest.relative_to(O))
     refs.extend({'source_file':fid,'source_path_id':obj.path_id,**q} for q in findrefs(tree))
    except Exception as e:
     r['tree_error']=type(e).__name__+': '+str(e)[:300]
     if kind in {'MonoBehaviour','AnimationClip','Avatar'}:
      folder.mkdir(exist_ok=True); dest=folder/(stem+'.bin'); dest.write_bytes(obj.get_raw_data()); r['raw']=str(dest.relative_to(O))
  except Exception as e:
   r['error']=type(e).__name__+': '+str(e)[:400]; errors.append(r.copy())
  rows.append(r)
start=time.time(); bundles=sorted((R/'assets/aa/Android').glob('*.bundle'))
(O/'_manifests').mkdir(exist_ok=True)
if len(sys.argv)>2 and sys.argv[1]=='--worker':
 source=Path(sys.argv[2]); label=source.stem if source.is_file() else 'player_data'
 try:process(UnityPy.load(str(source)),label)
 except Exception as e:errors.append({'source':str(source),'error':str(e)})
 (O/'_manifests'/(label+'.json')).write_text(json.dumps({'rows':rows,'refs':refs,'sources':sources,'errors':errors},default=default,separators=(',',':')))
 print(label,len(rows),len(errors),flush=True)
 # Some UnityPy native readers crash during interpreter teardown. The complete
 # manifest and outputs are closed above; isolate and reclaim native state at exit.
 os._exit(0)
def run_source(source):
 label=source.stem if source.is_file() else 'player_data'; m=O/'_manifests'/(label+'.json')
 if not m.exists():
  with (O/'_manifests'/(label+'.log')).open('w') as log:
   result=subprocess.run([sys.executable,str(Path(__file__)), '--worker',str(source)],stdout=log,stderr=log)
  if result.returncode:
   last=O/'_manifests'/('last_'+label+'.json')
   return {'errors':[{'source':str(source),'exit_code':result.returncode,'last_object':json.loads(last.read_text()) if last.exists() else None}]}
 return json.loads(m.read_text())
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
 for result in pool.map(run_source,bundles+[R/'assets/bin/Data']):
  rows.extend(result.get('rows',[]));refs.extend(result.get('refs',[]));sources.extend(result.get('sources',[]));errors.extend(result.get('errors',[]))
  print('completed source objects',len(rows),'errors',len(errors),flush=True)
for name,value in [('inventory.json',rows),('references.json',refs),('serialized_files.json',sources),('errors.json',errors)]:
 (O/name).write_text(json.dumps(value,default=default,separators=(',',':')))
summary={'unitypy':UnityPy.__version__,'source_apk_sha256':hashlib.sha256((B/'input/quirk-0-15-11645.apk').read_bytes()).hexdigest(),'objects':len(rows),'class_counts':dict(collections.Counter(r['type'] for r in rows)),'export_counts':dict(collections.Counter(r['type'] for r in rows if r.get('artifact'))),'references':len(refs),'errors':len(errors),'tree_errors':sum('tree_error' in r for r in rows),'elapsed_seconds':round(time.time()-start,2)}
(O/'summary.json').write_text(json.dumps(summary,indent=2)); print(json.dumps(summary,indent=2),flush=True)
