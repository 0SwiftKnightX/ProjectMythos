from pathlib import Path
import sys,json,re,hashlib,collections,time,os,subprocess,concurrent.futures
import UnityPy
from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator
from UnityPy.helpers.TypeTreeNode import TypeTreeNode
ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'integration/native/decoded/components';OUT.mkdir(parents=True,exist_ok=True)
MAN=OUT/'_manifests';MAN.mkdir(exist_ok=True)
if len(sys.argv)==1:
 original=json.loads((ROOT/'output/QuirkAssets/inventory.json').read_text())
 labels={r['source'] for r in original if r['type']=='MonoBehaviour'}
 files=sorted(p for p in (ROOT/'extracted/assets/aa/Android').glob('*.bundle') if p.stem in labels)
 if 'player_data' in labels:files.append(ROOT/'extracted/assets/bin/Data')
 def work(p):
  label=p.stem if p.is_file() else 'player_data'
  with (MAN/(label+'.log')).open('w') as log:
   r=subprocess.run([sys.executable,__file__,str(p)],stdout=log,stderr=log)
  print(label,r.returncode,flush=True)
  return label,r.returncode
 with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(work,files))
 rows=[];refs=[]
 for label,code in results:
  p=MAN/(label+'.json')
  if p.exists():
   d=json.loads(p.read_text());rows.extend(d['rows']);refs.extend(d['refs'])
  else:rows.append({'source':label,'status':'worker_failed','exit_code':code})
 (OUT/'manifest.json').write_text(json.dumps(rows,separators=(',',':')))
 (OUT/'references.json').write_text(json.dumps(refs,separators=(',',':')))
 summary={'generator':'TypeTreeGeneratorAPI 0.0.10 + IL2CPP DummyDll metadata','unity_version':'2019.2.20f1','count':len(rows),'decoded':sum(r['status'].startswith('decoded') for r in rows),'unresolved':sum(r['status']=='unresolved' for r in rows),'worker_failures':sum(r['status']=='worker_failed' for r in rows),'references':len(refs),'type_counts':dict(collections.Counter(r.get('type','<script unresolved>') for r in rows if r['status'].startswith('decoded'))),'validation':'UnityPy check_read=True enforces exact full object byte consumption; schemas reconstructed from original managed field metadata, not guessed.'}
 (OUT/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
 os._exit(0)
G=TypeTreeGenerator('2019.2.20f1');G.load_local_dll_folder(str(ROOT/'native/output/DummyDll'));node_cache={}
rows=[];refs=[];start=time.time()
def safe(v):return re.sub(r'[^A-Za-z0-9_.-]+','_',str(v))[:100] or 'unnamed'
def default(v):
 if isinstance(v,bytes):return {'byte_count':len(v),'sha256':hashlib.sha256(v).hexdigest()}
 if hasattr(v,'tolist'):return v.tolist()
 return str(v)
def findrefs(v,path=''):
 if isinstance(v,dict):
  if 'm_FileID' in v and 'm_PathID' in v:yield {'property':path,'file_id':v['m_FileID'],'path_id':v['m_PathID']}
  for k,x in v.items():yield from findrefs(x,path+'.'+k if path else k)
 elif isinstance(v,list):
  for i,x in enumerate(v):yield from findrefs(x,f'{path}[{i}]')
files=[Path(sys.argv[1])]
for source in files:
 label=source.stem if source.is_file() else 'player_data'
 env=UnityPy.load(str(source));env.typetree_generator=G
 for obj in env.objects:
  if obj.type.name!='MonoBehaviour':continue
  fid=label+'/'+safe(obj.assets_file.name);key=hashlib.sha1(fid.encode()).hexdigest()[:10]+'_'+str(obj.path_id)
  row={'source':label,'serialized_file':fid,'path_id':obj.path_id,'byte_size':obj.byte_size}
  try:
   head=obj.parse_monobehaviour_head();script=head.m_Script.deref_parse_as_object()
   full=(script.m_Namespace+'.' if script.m_Namespace else '')+script.m_ClassName
   row.update(assembly=script.m_AssemblyName,type=full,script_reference={'m_FileID':head.m_Script.m_FileID,'m_PathID':head.m_Script.m_PathID})
   cache_key=(script.m_AssemblyName,full)
   if cache_key not in node_cache:
    raw=G.get_nodes(script.m_AssemblyName,full)
    # Standard Unity MonoBehaviour m_Enabled alignment, verified independently
    # against original built-in MonoBehaviour header below.
    fixed=[]
    for i,n in enumerate(raw):
     typ=n.m_Type
     # A string collection has Array/size/string(data), while a scalar
     # string has Array/size/char(data). Preserve original child layout;
     # correct API0.0.10's erroneous scalar string label on the former.
     if typ=='string' and i+3<len(raw) and raw[i+1].m_Type=='Array' and raw[i+1].m_Level==n.m_Level+1 and raw[i+3].m_Name=='data' and raw[i+3].m_Type=='string' and raw[i+3].m_Level==n.m_Level+2:
      typ='vector'
     flags=(n.m_MetaFlag|16384) if n.m_Level==1 and n.m_Name=='m_Enabled' else n.m_MetaFlag
     fixed.append(TypeTreeNode(n.m_Level,typ,n.m_Name,0,0,m_MetaFlag=flags))
    node_cache[cache_key]=TypeTreeNode.from_list(fixed)
   node=node_cache[cache_key]
   tree=obj.read_typetree(nodes=node,check_read=True)
   assert tree['m_Script']==row['script_reference'], 'reconstructed header disagrees with original MonoBehaviour header'
   assert tree['m_GameObject']=={'m_FileID':head.m_GameObject.m_FileID,'m_PathID':head.m_GameObject.m_PathID}, 'GameObject pointer mismatch'
   dest=OUT/(key+'_'+safe(full)+'.json');dest.write_text(json.dumps(tree,default=default,separators=(',',':')))
   row.update(artifact=str(dest.relative_to(ROOT/'integration/native/decoded')),status='decoded_full_byte_consumption',name=tree.get('m_Name',''))
   refs.extend({'source_file':fid,'source_path_id':obj.path_id,**q} for q in findrefs(tree))
  except Exception as ex:row.update(status='unresolved',error=type(ex).__name__+': '+str(ex)[:400])
  rows.append(row)
 print(label,'objects',len(rows),'decoded',sum(r['status'].startswith('decoded') for r in rows),flush=True)
 (MAN/(label+'.json')).write_text(json.dumps({'rows':rows,'refs':refs},default=default,separators=(',',':')))
print('decoded',len(rows),flush=True)
os._exit(0)
