from pathlib import Path
import json,re,collections
ROOT=Path(__file__).resolve().parents[3];assets=ROOT/'output/QuirkAssets';out=ROOT/'integration/native/decoded'
component_dir=out/'components'
if (component_dir/'manifest.json').exists():
 component_rows=json.loads((component_dir/'manifest.json').read_text());collection=next(r for r in component_rows if r.get('type')=='VoxelPrefabCollection' and r.get('artifact'));source={'source':collection,'data':json.loads((out/collection['artifact']).read_text())};(out/'voxel-prefab-collection.json').write_text(json.dumps(source,indent=2))
else:source=json.loads((out/'voxel-prefab-collection.json').read_text())
files=json.loads((assets/'serialized_files.json').read_text());byfile={x['id']:x for x in files};byname=collections.defaultdict(list)
for f in files:byname[f['name']].append(f['id'])
rows=json.loads((assets/'inventory.json').read_text());objects={(x['serialized_file'],x['path_id']):x for x in rows}
text=(ROOT/'native/output/dump.cs').read_text();m=re.search(r'public enum VoxelType[^\n]*\n\{(.*?)\n\}',text,re.S);type_names={int(v):k for k,v in re.findall(r'public const VoxelType (\w+) = (\d+);',m.group(1))} if m else {}
source_file=source['source']['serialized_file'];records=[]
for index,ptr in enumerate(source['data']['prefabCollection']):
 if ptr['m_FileID']==0:target=source_file
 else:
  external=byfile[source_file]['externals'][ptr['m_FileID']-1]['path'];choices=byname.get(external,[]);target=choices[0] if len(choices)==1 else None
 obj=objects.get((target,ptr['m_PathID']));record={'voxel_type':index,'voxel_type_name':type_names.get(index),'pointer':ptr,'target_file':target,'target_path_id':ptr['m_PathID'],'object_name':obj.get('name') if obj else None,'tree':obj.get('tree') if obj else None,'resolved':obj is not None};records.append(record)
result={'source':source['source'],'lookup_semantics':'original prefabCollection array index = voxel type; native GetPrefabUpdate 0x13618ec indexes this table and clamps out-of-range types to37','entry_count':len(records),'unresolved_count':sum(not x['resolved'] for x in records),'entries':records}
(out/'voxel-prefab-map.json').write_text(json.dumps(result,indent=2));print('entries',len(records),'unresolved',result['unresolved_count']);print(records[:5])
