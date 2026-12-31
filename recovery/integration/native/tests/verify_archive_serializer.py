"""Original ARM64 SerializeVoxels with host BinaryWriter/JsonUtility boundaries."""
from pathlib import Path
import sys,json,struct,hashlib,dataclasses,time
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/'integration/native/src'))
from native_runtime import NativeRuntime
from quirk_archive import decode_uga,encode_payload,Payload,encode_u7
from unicorn.arm64_const import *
r=NativeRuntime();writer_class=r.alloc(0x400);writer=r.alloc(32);r.q(writer,writer_class);r.write(0x45eaf59,b'\1');r.q(0x42f0f38,r.alloc(8));output=bytearray();metadata_text='';string_addr=r.alloc(32)
def callback_address(name,fn):
 a=r.alloc(16);r.write(a,bytes.fromhex('c0035fd6'));r.hook(a,name,fn);return a
for offset,name,fmt,bits in [(0x230,'Write(Int16)','H',16),(0x240,'Write(UInt16)','H',16),(0x250,'Write(Int32)','I',32),(0x1c0,'Write(Byte)','B',8)]:
 def primitive(rt,fmt=fmt,bits=bits):output.extend(struct.pack('<'+fmt,rt.reg(UC_ARM64_REG_X1)&((1<<bits)-1)))
 r.q(writer_class+offset,callback_address(name,primitive))
def write_string(rt):
 data=metadata_text.encode('utf8');output.extend(encode_u7(len(data)));output.extend(data)
r.q(writer_class+0x2a0,callback_address('Write(String)',write_string));r.q(writer_class+0x1a0,callback_address('Flush',lambda rt:None));r.hook(0x314dc70,'JsonUtility.ToJson',lambda rt:rt.reg(UC_ARM64_REG_X0,string_addr))
records=[];start=time.monotonic()
for source in sorted((ROOT/'extracted/assets/offline').glob('*.uga')):
 a=decode_uga(source.read_bytes());p=a.payload;metadata_text=p.metadata_text;output.clear()
 blob=b''.join(struct.pack('<H3hBBhH',v.voxel_type,*v.grid_position,v.packed_rotation,0,v.dye_id,0) for v in p.voxels);array=r.array(len(p.voxels),14,blob);pointer=r.alloc(8);r.q(pointer,array)
 r.run(0x177a0d4,args=(writer,pointer,0,p.game_mode,0),max_instructions=10000000)
 expected=encode_payload(Payload(9,p.metadata_text,p.game_mode,tuple(dataclasses.replace(v,stored_rotation_byte=None) for v in p.voxels),True))
 assert bytes(output)==expected,(source.name,len(output),len(expected))
 records.append({'file':source.name,'input_version':p.version,'original_writer_output_version':9,'voxel_count':len(p.voxels),'native_serialized_bytes_equal':True,'payload_sha256':hashlib.sha256(output).hexdigest()});print(source.name,'native serializer byte-exact',len(output),flush=True)
report={'original_method':'GameArchive.SerializeVoxels0x177a0d4','archives':len(records),'voxel_records':sum(v['voxel_count'] for v in records),'mismatches':0,'hooks':r.call_counts,'elapsed_seconds':time.monotonic()-start,'scope':'Original native writer emits version9; host BinaryWriter primitive functions and original metadata JSON string supplied as library boundaries. Full output payload bytes compared.','records':records};(ROOT/'integration/native/evidence/archive-native-serialization.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items() if k!='records'},indent=2))
