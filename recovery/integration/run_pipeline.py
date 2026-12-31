#!/usr/bin/env python3
"""One-command APK recovery and original-scene inspection builds.
Exit 0 means requested build stages passed, not full gameplay equivalence.
Exit 1 means failed verification. Exit 2 means required inputs are blocked.
"""
import argparse,collections,hashlib,importlib.util,json,os,re,shutil,subprocess,sys,time,zipfile,zlib
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
APK_SHA256='998d2cb3e5918d3c8ba03ba7fea29fcf8f542861e08fe56fada354293e73fa0c'
def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def read(p):return json.loads(p.read_text())
def write(p,v):
 p.parent.mkdir(parents=True,exist_ok=True);t=p.with_name(p.name+'.tmp');t.write_text(json.dumps(v,indent=2)+'\n');t.replace(p)
class Blocked(RuntimeError):pass
class Pipeline:
 def __init__(self,a):
  self.a=a;self.root=a.workspace.resolve();self.project=self.root/'integration/godot';self.state=self.root/'integration/pipeline-evidence';self.state.mkdir(parents=True,exist_ok=True)
  self.out=self.root/'integration/builds';self.tools=self.root/'ci/android';self.assets=self.root/'output/QuirkAssets';self.python=self.root/'ci/installed/venv/bin/python'
  if not self.python.exists():self.python=Path(sys.executable)
  self.godot=self.tools/'godot/Godot_v4.3-stable_linux.x86_64'
  self.env={**os.environ,'JAVA_HOME':str(self.tools/'jdk17'),'ANDROID_HOME':str(self.tools/'sdk'),'ANDROID_SDK_ROOT':str(self.tools/'sdk'),'XDG_CONFIG_HOME':str(self.tools/'godot-config'),'PYTHONPATH':os.pathsep.join(str(self.root/p) for p in ['native/python','deps'])}
  self.env['PATH']=str(self.tools/'jdk17/bin')+os.pathsep+self.env.get('PATH','')
  self.result={'started_utc':datetime.now(timezone.utc).isoformat(),'status':'running','source_apk_sha256':APK_SHA256,'milestone':'Original-scene inspection','complete_gameplay_port':False,'stages':{},'artifacts':[],'fidelity':{'status':'blocked','reason':'Full gameplay, shader, animation, physics and VR equality remain unverified.'}};self.current=''
 def save(self):write(self.state/'pipeline-status.json',self.result)
 def require(self,*paths):
  missing=[str(p) for p in paths if not p.exists()]
  if missing:raise Blocked('Missing required inputs: '+', '.join(missing))
 def run(self,cmd,timeout=1800,engine=False):
  log=self.state/(self.current+'.log');offset=log.stat().st_size if log.exists() else 0
  with log.open('a') as f:
   f.write(json.dumps({'command':list(map(str,cmd)),'cwd':str(self.root)})+'\n');f.flush()
   p=subprocess.run(list(map(str,cmd)),cwd=self.root,env=self.env,stdout=f,stderr=subprocess.STDOUT,timeout=timeout)
  with log.open('rb') as f:f.seek(offset);text=f.read().decode(errors='replace')
  if p.returncode:raise RuntimeError(f'Exit {p.returncode}; see {log}')
  if engine and re.search(r'(?:SCRIPT ERROR:|Parse Error:|ERROR:)',text):raise RuntimeError(f'Engine errors despite exit 0; see {log}')
  return text
 def stage(self,name,fn,deps=()):
  self.current=name;bad=[d for d in deps if self.result['stages'].get(d,{}).get('status') not in ('passed','partial')]
  if bad:self.result['stages'][name]={'status':'blocked','reason':'Unavailable dependencies: '+', '.join(bad)};self.save();return
  self.result['stages'][name]={'status':'running'};self.save();print(json.dumps({'stage':name,'status':'running'}),flush=True)
  log=self.state/(name+'.log')
  if log.exists():log.unlink()
  start=time.monotonic()
  try:r={'status':'passed',**(fn() or {})}
  except Blocked as e:r={'status':'blocked','reason':str(e)}
  except Exception as e:r={'status':'failed','reason':type(e).__name__+': '+str(e)}
  r['elapsed_seconds']=round(time.monotonic()-start,3)
  if log.exists():r.update(log=str(log),log_sha256=digest(log))
  self.result['stages'][name]=r;self.save();print(json.dumps({'stage':name,**r}),flush=True)
 def source(self):
  self.apk=self.a.apk or self.root/'input/quirk-0-15-11645.apk';self.require(self.apk);actual=digest(self.apk)
  if actual!=APK_SHA256:raise RuntimeError(f'Version-specific recovery requires {APK_SHA256}; got {actual}')
  return {'path':str(self.apk),'sha256':actual}
 def extract(self):
  dest=self.root/'extracted';records=[]
  with zipfile.ZipFile(self.apk) as z:
   for i in z.infolist():
    p=dest/i.filename
    if not p.resolve().is_relative_to(dest.resolve()):raise RuntimeError('Unsafe APK member: '+i.filename)
    if i.is_dir():p.mkdir(parents=True,exist_ok=True);continue
    valid=p.is_file() and p.stat().st_size==i.file_size and zlib.crc32(p.read_bytes())&0xffffffff==i.CRC
    if not valid:
     p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.extracting')
     with z.open(i) as src,tmp.open('wb') as out:shutil.copyfileobj(src,out)
     tmp.replace(p)
    records.append({'path':i.filename,'bytes':i.file_size,'sha256':digest(p)})
  write(self.state/'extracted-files.json',records)
  icon=dest/'res/mipmap-xxxhdpi-v4/app_icon.png';self.require(icon);target=self.project/'app/source_icon.png';target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(icon,target)
  write(self.project/'evidence/source_icon.json',{'source_apk_sha256':APK_SHA256,'source_apk_member':'res/mipmap-xxxhdpi-v4/app_icon.png','sha256':digest(icon),'conversion':'byte-exact supplied APK icon'})
  return {'files':len(records),'all_members_crc_checked':True}
 def toolchain(self):
  if not self.a.no_install:
   script=self.root/'integration/tools/bootstrap_export_tools.py';self.require(script);self.run([sys.executable,script,'--directory',self.tools],7200)
  if not all((self.root/p).is_file() for p in ['ci/installed/venv/bin/python','ci/installed/dotnet/dotnet','ci/installed/il2cppdumper/Il2CppDumper.dll']) and not self.a.no_install:
   candidates=[self.root/'ci/bootstrap-quirk.sh',self.root/'tools/bootstrap-quirk.sh'];bootstrap=next((p for p in candidates if p.is_file()),candidates[0]);self.require(bootstrap)
   self.env.update(MYTHOS_TOOL_ROOT=str(self.root/'ci/installed'),MYTHOS_SKIP_APT='1');self.run(['bash',bootstrap],7200)
  self.python=self.root/'ci/installed/venv/bin/python';self.require(self.python)
  probe=subprocess.run([str(self.python),'-c','import UnityPy,elftools,capstone,unicorn,TypeTreeGeneratorAPI'],env=self.env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  if probe.returncode:
   if self.a.no_install:raise Blocked('Required Python recovery dependencies are missing')
   self.run([self.python,'-m','pip','install','UnityPy==1.26.2','pyelftools==0.33','capstone==5.0.9','unicorn==2.1.4','TypeTreeGeneratorAPI==0.0.10'],1200)
  self.require(self.godot,self.tools/'jdk17/bin/javac',self.tools/'sdk/build-tools/34.0.0/aapt')
  return {'godot':self.run([self.godot,'--version'],60).splitlines()[-1],'manifest':str(self.tools/'export-toolchain.json')}
 def metadata(self):
  binary=self.root/'extracted/lib/arm64-v8a/libil2cpp.so';metadata=self.root/'extracted/assets/bin/Data/Managed/Metadata/global-metadata.dat';self.require(binary,metadata)
  hashes={'binary_sha256':digest(binary),'metadata_sha256':digest(metadata)};out=self.root/'native/output';proof=self.root/'native/evidence/native-verification.json'
  cached=proof.is_file() and all(read(proof).get(k)==v for k,v in hashes.items())
  if not cached or not (out/'DummyDll/Assembly-CSharp.dll').is_file():
   dotnet=self.root/'ci/installed/dotnet/dotnet';dumper=self.root/'ci/installed/il2cppdumper/Il2CppDumper.dll';self.require(dotnet,dumper);out.mkdir(parents=True,exist_ok=True);self.run([dotnet,dumper,binary,metadata,out],1200)
  self.require(out/'dump.cs',out/'script.json',out/'DummyDll/Assembly-CSharp.dll');methods=read(out/'script.json').get('ScriptMethod',[])
  if not methods:raise RuntimeError('No native method signatures recovered')
  return {**hashes,'method_signature_records':len(methods),'source_verified_cached_recovery':cached,'scope':'Signatures and native addresses; not every original method body.'}
 def visuals(self):
  script=self.root/'extract_visuals.py';self.require(script);self.run([self.python,script],3600);s=read(self.assets/'summary.json')
  if s.get('source_apk_sha256')!=APK_SHA256:raise RuntimeError('Visual extraction source provenance mismatch')
  return {'status':'partial' if s.get('errors') or s.get('tree_errors') else 'passed',**s}
 def components(self):
  script=self.root/'integration/native/src/recover_components.py';self.component_root=self.root/'integration/native/decoded/components';summary=self.component_root/'summary.json';self.require(script)
  if not summary.exists():self.run([self.python,script],1800)
  self.run([self.python,self.root/'integration/native/src/finalize_components.py'],300)
  s=read(summary);self.require(self.component_root/'references.json')
  original={(r['serialized_file'],r['path_id']) for r in read(self.assets/'inventory.json') if r['type']=='MonoBehaviour' and r.get('tree')}
  recovered=read(self.component_root/'manifest.json')
  collections=[r for r in recovered if r.get('type')=='VoxelPrefabCollection' and r['status'].startswith('decoded')]
  if len(collections)!=1:raise RuntimeError('Original VoxelPrefabCollection must resolve uniquely')
  record=collections[0];data=read(self.root/'integration/native/decoded'/record['artifact']);write(self.root/'integration/native/decoded/voxel-prefab-collection.json',{'source':record,'data':data})
  unknown=[r for r in recovered if not r['status'].startswith('decoded') and (r['serialized_file'],r['path_id']) not in original]
  return {'status':'partial' if unknown else 'passed',**s,'combined_unresolved':len(unknown),'scope':'Exact-byte decoding combined with existing original type trees. Unknown objects remain explicit.'}
 def references(self):
  candidates=[self.root/'ci/audit_unity_references.py',self.root/'tools/audit_unity_references.py'];script=next((p for p in candidates if p.is_file()),candidates[0]);self.require(script)
  spec=importlib.util.spec_from_file_location('unity_pptr_audit',script);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.self_test();docs=[]
  for p in sorted((self.assets/'_manifests').glob('*.json')):
   if p.name.startswith('last_'):continue
   d=read(p)
   if all(k in d for k in ('sources','rows','refs')):docs.append(d)
  sources,objects,names,sd,od=m.build_index(docs)
  if not objects or sd or od:raise RuntimeError('Empty or ambiguous serialized object index')
  refs={};conflicts=[]
  for r in [r for d in docs for r in d['refs']]+read(self.root/'integration/native/decoded/components/references.json'):
   key=(r['source_file'],r['source_path_id'],r['property'])
   if key in refs and refs[key]!=r:conflicts.append({'key':key,'first':refs[key],'second':r})
   refs[key]=r
  counts=collections.Counter();unresolved=[]
  with (self.state/'reference_edges.jsonl').open('w') as f:
   for r in refs.values():
    result=m.resolve(r,sources,objects,names);counts[result['status']]+=1;edge={**r,**result};f.write(json.dumps(edge,separators=(',',':'))+'\n')
    if result['status'] not in ('resolved','null'):unresolved.append(edge)
  write(self.state/'unresolved-references.json',unresolved);write(self.state/'reference-conflicts.json',conflicts)
  if conflicts:raise RuntimeError(f'{len(conflicts)} conflicting recovered reference fields')
  return {'status':'partial' if unresolved else 'passed','references':len(refs),'counts':dict(counts),'unresolved':len(unresolved),'ambiguous_targets_are_never_guessed':True}
 def native_parity(self):
  native=self.root/'integration/native/src/native_runtime.py';math=self.root/'native/godot/verify_math.gd';grid=self.root/'integration/native/emulate_grid.py';self.require(native,math,grid)
  self.run([self.python,native],300);self.run([self.python,grid],300)
  (self.project/'tests/data').mkdir(parents=True,exist_ok=True);shutil.copyfile(self.root/'integration/native/grid/native_grid_vectors.json',self.project/'tests/data/native_grid_vectors.json')
  emulator=self.root/'native/emulate_gizmo_math.py';self.require(emulator);(self.root/'native/evidence').mkdir(parents=True,exist_ok=True)
  self.run([self.python,emulator],300);shutil.copyfile(self.root/'native/evidence/native-math-vectors.json',math.parent/'native-math-vectors.json')
  self.run([self.godot,'--headless','--path',math.parent,'--script',math],120,True)
  rotation=read(self.root/'integration/native/evidence/cardinal-rotations.json')
  if not rotation.get('roundtrip_native_verified') or rotation.get('count')!=24:raise RuntimeError('Original native rotation parity failed')
  self.run([self.python,self.root/'integration/native/src/quirk_archive.py'],600)
  self.run([self.python,self.root/'integration/native/tests/verify_archive_native.py'],1800)
  self.run([self.python,self.root/'integration/native/tests/verify_archive_serializer.py'],600)
  self.run([self.python,self.root/'integration/native/tests/test_quirk_archive.py'],120)
  self.run([self.godot,'--headless','--path',self.root/'integration/native/godot','--script','verify_archives.gd','--',self.root/'extracted/assets/offline',self.root/'integration/native/decoded/worlds',self.root/'integration/native/evidence/godot-archive-verification.json'],600,True)
  return {'rotations':24,'math':read(math.parent/'verification-result.json'),'archives':read(self.root/'integration/native/evidence/archive-native-verification.json'),'scope':'Executed original native subsets; legacy Euler boundary is documented in archive evidence.'}
 def render(self,args,timeout=600):
  helper=self.root/'integration/tools/with_display.py';self.require(helper,self.root/'ci/xvfb/root/usr/bin/Xvfb')
  return self.run([self.python,helper,'--',self.godot,'--audio-driver','Dummy',*args],timeout,True)
 def convert(self):
  script=self.root/'integration/convert_unity_scene.py';self.require(script)
  worlds=self.a.world or [self.root/'integration/native/decoded/worlds/lobby12.json']
  scenes=list(self.a.scene)
  for world in worlds:
   self.require(world);background=read(world).get('metadata',{}).get('scene')
   if background and background not in scenes:scenes.append(background)
  for scene in scenes:self.run([self.python,script,'--scene',scene,'--project',self.project],1800)
  self.require(self.root/'integration/native/src/export_prefab_map.py')
  self.run([self.python,self.root/'integration/native/src/export_prefab_map.py'],300)
  for world in worlds:self.run([self.python,script,'--world',world,'--project',self.project],1800)
  self.run([self.godot,'--headless','--path',self.project,'--editor','--import'],1800,True)
  self.require(self.project/'tools/build_recovered_scene.gd')
  for scene in scenes+['UGA_'+world.stem for world in worlds]:self.render(['--path',self.project,'--script','res://tools/build_recovered_scene.gd','--','--scene='+scene],900)
  return {'scenes_requested':scenes,'worlds_requested':[str(w) for w in worlds],'project':str(self.project)}
 def validate(self):
  self.require(self.project/'project.godot');self.run([self.godot,'--headless','--editor','--path',self.project,'--quit'],1800,True)
  tests=['local_session_test.gd','grid_native_test.gd','validate_recovered_scenes.gd','app_flow_test.gd']
  for script in tests:
   self.require(self.project/'tests'/script);self.render(['--path',self.project,'--script','res://tests/'+script],600)
  return {'tests':tests,'engine':'Godot4.3','all_required_checks_passed':True}
 def export_target(self,target):
  presets={'android':('Android Scene Inspection','MythosSceneInspection.apk'),'windows':('Windows Scene Inspection','MythosSceneInspection.exe'),'linux':('Linux Scene Inspection','MythosSceneInspection.x86_64')}
  preset,name=presets[target];dest=self.out/target/name;dest.parent.mkdir(parents=True,exist_ok=True)
  self.run([self.godot,'--headless','--path',self.project,'--export-debug',preset,dest],1800,True);self.require(dest)
  result={'path':str(dest),'bytes':dest.stat().st_size,'sha256':digest(dest),'scope':'Original-scene inspection; incomplete gameplay port.'}
  if target=='android':
   permissions=self.run([self.tools/'sdk/build-tools/34.0.0/aapt','dump','permissions',dest],60)
   if 'android.permission.INTERNET' in permissions:raise RuntimeError('APK unexpectedly requests INTERNET')
   self.run([self.tools/'sdk/build-tools/34.0.0/apksigner','verify','--verbose',dest],60)
   with zipfile.ZipFile(dest) as z:
    files=z.namelist()
    for name in ['offline_policy.json','scene_catalog.json']:
     if not any(x.endswith(name) for x in files):raise RuntimeError('Required JSON omitted from APK: '+name)
   result.update(internet_permission=False,debug_signature_verified=True)
  if target=='windows':
   with dest.open('rb') as f:
    if f.read(2)!=b'MZ':raise RuntimeError('Windows export is not a PE executable')
  self.result['artifacts'].append(result);return result
 def linux_runtime(self):
  exe=self.out/'linux/MythosSceneInspection.x86_64';self.require(exe)
  text=self.run([exe,'--headless','--audio-driver','Dummy','--quit-after','180'],120,True)
  if 'MYTHOS_INSPECTION_READY' not in text:raise RuntimeError('Export never reached inspection startup marker')
  result={'startup_marker':True,'frames':180,'runtime':'passed','scope':'Actual exported executable startup; not full gameplay verification.'}
  trace=self.state/'linux-network-syscalls.log'
  if not shutil.which('strace'):return {**result,'status':'partial','network_trace':'blocked','reason':'strace unavailable','observed_internet_calls':None}
  try:self.run(['strace','-f','-e','trace=network','-o',trace,exe,'--headless','--audio-driver','Dummy','--quit-after','180'],120,True)
  except RuntimeError as error:
   log=(self.state/(self.current+'.log')).read_text()
   if 'Operation not permitted' in log or 'Permission denied' in log:return {**result,'status':'partial','network_trace':'blocked','reason':'Execution environment denies ptrace; empty trace is not evidence of offline behavior.','observed_internet_calls':None}
   raise error
  calls=[l for l in trace.read_text().splitlines() if re.search(r'(?:connect|sendto|sendmsg)\(',l) and 'AF_INET' in l]
  if calls:write(self.state/'unexpected-network-calls.json',calls);raise RuntimeError('Unexpected IPv4/IPv6 network calls')
  return {**result,'network_trace':'passed','observed_internet_calls':0}
 def execute(self):
  self.stage('source_integrity',self.source)
  self.stage('extract_apk',self.extract,['source_integrity'])
  self.stage('export_toolchain',self.toolchain)
  self.stage('native_metadata',self.metadata,['extract_apk','export_toolchain'])
  self.stage('visual_recovery',self.visuals,['extract_apk','export_toolchain'])
  self.stage('custom_components',self.components,['native_metadata','visual_recovery'])
  self.stage('component_references',self.references,['custom_components'])
  self.stage('native_parity',self.native_parity,['native_metadata','export_toolchain'])
  self.stage('scene_conversion',self.convert,['component_references','export_toolchain'])
  self.stage('godot_validation',self.validate,['scene_conversion','native_parity','export_toolchain'])
  for target in self.a.targets:self.stage('export_'+target,lambda t=target:self.export_target(t),['godot_validation'])
  if 'linux' in self.a.targets:self.stage('linux_runtime',self.linux_runtime,['export_linux'])
  statuses={v['status'] for v in self.result['stages'].values()};self.result['status']='failed' if 'failed' in statuses else 'blocked' if 'blocked' in statuses else 'inspection_build_complete_with_fidelity_gaps'
  self.result['finished_utc']=datetime.now(timezone.utc).isoformat();self.result['build_targets_completed']=all(self.result['stages'].get('export_'+t,{}).get('status')=='passed' for t in self.a.targets);self.save()
  print(json.dumps({'status':self.result['status'],'build_targets_completed':self.result['build_targets_completed'],'report':str(self.state/'pipeline-status.json')}),flush=True)
  return 1 if 'failed' in statuses else 2 if 'blocked' in statuses else 0

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--workspace',type=Path,default=ROOT);p.add_argument('--apk',type=Path);p.add_argument('--scene',action='append',default=[]);p.add_argument('--world',type=Path,action='append',default=[]);p.add_argument('--targets',nargs='+',choices=['android','windows','linux'],default=['android','windows','linux']);p.add_argument('--no-install',action='store_true');a=p.parse_args()
 if not a.scene:a.scene=['GizmoBuildHomeMountain']
 raise SystemExit(Pipeline(a).execute())
if __name__=='__main__':main()
