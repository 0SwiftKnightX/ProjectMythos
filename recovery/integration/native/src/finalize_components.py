"""Merge original valid embedded/base trees and preserve unavailable editor settings.
Never assign guessed field names to the two stripped settings payloads.
"""
from pathlib import Path
import json,collections,hashlib,shutil
ROOT=Path(__file__).resolve().parents[3];out=ROOT/'integration/native/decoded/components';assets=ROOT/'output/QuirkAssets'
rows=json.loads((out/'manifest.json').read_text());original=json.loads((assets/'inventory.json').read_text());bykey={(r['serialized_file'],r['path_id']):r for r in original};refs=json.loads((out/'references.json').read_text());added=0

def pointers(tree,path=''):
 if isinstance(tree,dict):
  if 'm_FileID' in tree and 'm_PathID' in tree:yield {'property':path,'file_id':tree['m_FileID'],'path_id':tree['m_PathID']}
  for k,v in tree.items():yield from pointers(v,path+'.'+k if path else k)
 elif isinstance(tree,list):
  for i,v in enumerate(tree):yield from pointers(v,f'{path}[{i}]')
for r in rows:
 if r['status']!='unresolved':continue
 orig=bykey[(r['serialized_file'],r['path_id'])]
 if orig.get('tree'):
  source=assets/orig['tree'];dest=out/('original_valid_'+source.name);shutil.copyfile(source,dest);tree=json.loads(source.read_text());r.update(status='decoded_original_tree',artifact=str(dest.relative_to(out.parent)),validation='Original UnityPy full-byte-consumption parse; no generated custom schema needed',original_tree_source=orig['tree']);r.pop('error',None);added+=1
  refs.extend({'source_file':r['serialized_file'],'source_path_id':r['path_id'],**q} for q in pointers(tree))
 else:
  source=assets/orig['raw'];opaque=out/'opaque_settings';opaque.mkdir(exist_ok=True);dest=opaque/source.name;shutil.copyfile(source,dest);r.update(raw_artifact=str(dest.relative_to(out.parent)),raw_sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),status='opaque_stripped_settings',reason='Original MonoScript identifies an editor/settings class absent from supplied IL2CPP managed metadata. Payload remains exact original bytes; unknown fields are not guessed.')
summary=json.loads((out/'summary.json').read_text());summary.update(decoded=sum(r['status'].startswith('decoded') for r in rows),reconstructed_custom_layouts=sum(r['status']=='decoded_full_byte_consumption' for r in rows),original_valid_tree_fallbacks=sum(r['status']=='decoded_original_tree' for r in rows),opaque_settings=sum(r['status']=='opaque_stripped_settings' for r in rows),unresolved=sum(not r['status'].startswith('decoded') for r in rows),references=len(refs),baseline_tree_errors=sum('tree_error' in r for r in original),baseline_errors_remaining=sum(not r['status'].startswith('decoded') for r in rows),schema_corrections=['Standard four-byte m_Enabled header alignment','string[]/List<string> outer node changed from erroneous scalar string to vector when original child schema is Array/size/string; scalar Array/size/char unchanged'])
(out/'manifest.json').write_text(json.dumps(rows,separators=(',',':')));(out/'references.json').write_text(json.dumps(refs,separators=(',',':')));(out/'summary.json').write_text(json.dumps(summary,indent=2));(out/'unresolved.json').write_text(json.dumps([r for r in rows if not r['status'].startswith('decoded')],indent=2));print(json.dumps({k:v for k,v in summary.items() if k!='type_counts'},indent=2))
