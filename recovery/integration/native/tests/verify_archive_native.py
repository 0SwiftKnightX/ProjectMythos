"""Compare real ARM64 DeserializeVoxelsPure outputs with the port on all28 files.
IL2CPP allocations and Unity JSON/UTF8 services are host fixtures. Legacy Unity
engine Euler conversion uses documented ZXY; all remaining loop/Pack/reader
instructions execute unchanged. Versions7-9 need no Euler approximation.
"""
from pathlib import Path
import sys,json,struct,hashlib,gzip,math,time
ROOT=Path(__file__).resolve().parents[3];sys.path.insert(0,str(ROOT/'integration/native/src'))
from native_runtime import NativeRuntime
from quirk_archive import decode_uga,encode_payload,qmul,f32,ROTATIONS
from unicorn.arm64_const import *
r=NativeRuntime();r.prepare_quaternions();r.write(0x45eb4c7,b'\1');r.write(0x45e884a,b'\1');r.write(0x45f5073,b'\1')
for got in (0x42bf658,0x42f49d8,0x430b368,0x432a038):r.type_info(got)
_,save_stat=r.type_info(0x4297978);prefabs=r.array(790,8);r.q(save_stat+0x48,prefabs)
# ByteStreamReader's UTF8 conversion remains an external library boundary.
strings={};metas={};utf8=r.alloc(32)
r.hook(0x23182f0,'Encoding.get_UTF8',lambda r:r.reg(UC_ARM64_REG_X0,utf8))
def get_string(r):
 data=r.read(r.reg(UC_ARM64_REG_X1),r.reg(UC_ARM64_REG_X2));address=r.alloc(32);strings[address]=data.decode('utf-8');r.reg(UC_ARM64_REG_X0,address)
r.hook(0x2319d94,'Encoding.GetString',get_string)
def from_json(r):
 text=strings[r.reg(UC_ARM64_REG_X0)];value=json.loads(text) if text else None;address=r.alloc(48) if value is not None else 0;metas[address]=value;r.reg(UC_ARM64_REG_X0,address)
r.hook(0x19bc0a8,'JsonUtility.FromJson',from_json)
def euler_radians(r):
 x,y,z=[struct.unpack('<f',struct.pack('<I',r.reg(UC_ARM64_REG_S0+i)))[0]/2 for i in range(3)]
 qx=(math.sin(x),0,0,math.cos(x));qy=(0,math.sin(y),0,math.cos(y));qz=(0,0,math.sin(z),math.cos(z));q=qmul(qy,qmul(qx,qz))
 for i,v in enumerate(q):r.reg(UC_ARM64_REG_S0+i,struct.unpack('<I',struct.pack('<f',v))[0])
r.hook(0x2623bd0,'Unity engine Internal_FromEulerRad (documented ZXY fixture)',euler_radians)
# Generic method-info cells are only passed to the external JsonUtility fixture.
r.q(0x42d94d8,r.alloc(8))
records=[];start=time.monotonic()
for source in sorted((ROOT/'extracted/assets/offline').glob('*.uga')):
 a=decode_uga(source.read_bytes());p=a.payload;data=encode_payload(p);array=r.array(len(data),1,data);reader=r.alloc(32);r.q(reader+16,array);outputs=r.alloc(32)
 addr=r.run(0x177a538,args=(reader,outputs,outputs+8,outputs+12,0),max_instructions=10000000)
 count=r.i(addr+24);assert count==len(p.voxels)+1,(source.name,count);assert r.i(outputs+12)==p.version;assert r.read(outputs+8,1)[0]==p.game_mode;assert metas[r.q(outputs)]==p.metadata
 expected=b''.join(struct.pack('<H3hBBhH',v.voxel_type if v.voxel_type<790 else 37,*v.grid_position,v.packed_rotation,0,v.dye_id,0) for v in p.voxels)
 actual=r.read(addr+32+14,len(p.voxels)*14)
 if actual!=expected:
  for i,v in enumerate(p.voxels):
   if actual[i*14:i*14+14]!=expected[i*14:i*14+14]:raise AssertionError((source.name,i,v,actual[i*14:i*14+14].hex(),expected[i*14:i*14+14].hex()))
 assert r.i(reader+24)==len(data)-(4 if p.property_count_present else 0)
 records.append({'file':source.name,'version':p.version,'voxel_count':len(p.voxels),'all_native_struct_bytes_match':True,'native_struct_sha256':hashlib.sha256(actual).hexdigest(),'reader_offset_matches':True,'metadata_matches':True,'legacy_engine_euler_fixture':p.version<7})
 print(source.name,len(p.voxels),'native structs exact',flush=True)
summary={'original_native_method':'GameArchive.DeserializeVoxelsPure0x177a538','archives':len(records),'voxel_records':sum(x['voxel_count'] for x in records),'mismatches':0,'elapsed_seconds':time.monotonic()-start,'hooks':r.call_counts,'scope':'Real original IL2CPP reader/voxel decoding/Pack/GetPrefabUpdate instructions. Host fixtures for allocation,UTF8,JSON and external Unity engine Euler operation on legacy6 archives. No instruction patches.','records':records}
(ROOT/'integration/native/evidence/archive-native-verification.json').write_text(json.dumps(summary,indent=2));print(json.dumps({k:v for k,v in summary.items() if k!='records'},indent=2))
