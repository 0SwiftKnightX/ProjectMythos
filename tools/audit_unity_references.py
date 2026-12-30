#!/usr/bin/env python3
"""Resolve recorded Unity PPtrs without synthesizing missing/ambiguous objects.

External-name basename/lowercase normalization matches UnityPy 1.26.2
classes/PPtr.py:deref and environment.py:simplify_filename.
Unlike first-match lookup, duplicate normalized names remain ambiguous.
"""
import argparse
import collections
import json
from pathlib import Path


def build_index(documents):
    sources, objects = {}, {}
    source_duplicates, object_duplicates = [], []
    names = collections.defaultdict(set)
    for doc in documents:
        for source in doc['sources']:
            sid = source['id']
            if sid in sources:
                source_duplicates.append(sid)
            sources[sid] = source
            names[source['name'].lower()].add(sid)
        for row in doc['rows']:
            key = (row['serialized_file'], row['path_id'])
            if key in objects:
                object_duplicates.append(key)
            objects[key] = row
    return sources, objects, names, source_duplicates, object_duplicates


def resolve(ref, sources, objects, names):
    if ref['path_id'] == 0:
        return {'status': 'null'}
    source_id = ref['source_file']
    if source_id not in sources:
        return {'status': 'missing_source'}
    file_id = ref['file_id']
    if file_id == 0:
        target = source_id
    elif file_id > 0:
        externals = sources[source_id]['externals']
        if file_id > len(externals):
            return {'status': 'external_index_out_of_bounds'}
        path = externals[file_id - 1]['path'].replace('\\', '/')
        if path in sources:
            candidates = {path}
        else:
            candidates = names.get(path.rsplit('/', 1)[-1].lower(), set())
        if not candidates:
            return {'status': 'missing_external_file', 'external_path': path}
        if len(candidates) != 1:
            return {'status': 'ambiguous_external_file', 'external_path': path, 'candidates': sorted(candidates)}
        target = next(iter(candidates))
    else:
        return {'status': 'invalid_negative_file_id'}
    obj = objects.get((target, ref['path_id']))
    if obj is None:
        return {'status': 'missing_target_object', 'target_file': target}
    return {'status': 'resolved', 'target_file': target, 'target_path_id': ref['path_id'], 'target_type': obj['type'], 'target_name': obj.get('name', ''), 'target_artifact': obj.get('artifact', obj.get('tree', ''))}


def self_test():
    a = {'id': 'a/fileA', 'name': 'fileA', 'externals': [{'path': 'archive:/fileB'}]}
    b = {'id': 'b/fileB', 'name': 'fileB', 'externals': []}
    doc = {'sources': [a,b], 'rows': [{'serialized_file': a['id'], 'path_id': 7, 'type': 'Transform'}, {'serialized_file': b['id'], 'path_id': 9, 'type': 'Mesh'}]}
    src, obj, names, _, _ = build_index([doc])
    ref = {'source_file': a['id'], 'file_id': 0, 'path_id': 7}
    assert resolve(ref,src,obj,names)['target_file']==a['id']
    assert resolve(dict(ref,path_id=0),src,obj,names)['status']=='null'
    assert resolve(dict(ref,file_id=1,path_id=9),src,obj,names)['target_file']==b['id']
    assert resolve(dict(ref,file_id=2,path_id=9),src,obj,names)['status']=='external_index_out_of_bounds'
    assert resolve(dict(ref,file_id=-1),src,obj,names)['status']=='invalid_negative_file_id'
    assert resolve(dict(ref,path_id=999),src,obj,names)['status']=='missing_target_object'
    names['fileb'].add('other/fileB')
    assert resolve(dict(ref,file_id=1,path_id=9),src,obj,names)['status']=='ambiguous_external_file'


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('manifests',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    self_test()
    paths=sorted(p for p in args.manifests.glob('*.json') if not p.name.startswith('last_'))
    documents=[]
    included=[]
    for p in paths:
        doc=json.loads(p.read_text())
        if all(k in doc for k in ('sources','refs','rows')):
            documents.append(doc);included.append(p.name)
    sources,objects,names,sd,od=build_index(documents)
    args.output.mkdir(parents=True,exist_ok=True)
    counts=collections.Counter(); unresolved=[]
    with (args.output/'reference_edges.jsonl').open('w') as stream:
        for doc in documents:
            for ref in doc['refs']:
                result=resolve(ref,sources,objects,names)
                counts[result['status']]+=1
                edge={**ref,**result}
                stream.write(json.dumps(edge,separators=(',',':'))+'\n')
                if result['status'] not in ('resolved','null'):unresolved.append(edge)
    summary={'manifest_count':len(included),'serialized_files':len(sources),'object_records':len(objects),'references':sum(counts.values()),'reference_status':dict(counts),'duplicate_source_ids':sd,'duplicate_object_keys':od,'manifest_files':included,'scope':'Only PPtr fields recorded by the extractor are audited. Null references are valid. Missing or ambiguous targets are explicitly unresolved; no assets or behavior are invented.','self_test':'7 resolution cases passed'}
    (args.output/'summary.json').write_text(json.dumps(summary,indent=2))
    (args.output/'unresolved_references.json').write_text(json.dumps(unresolved,indent=2))
    print(json.dumps({k:v for k,v in summary.items() if k!='manifest_files'},indent=2))

if __name__=='__main__':main()
