"""Quirk UGA6-9 codec recovered from original ARM64 DeserializeVoxelsPure.
Native evidence: 0x177a538, SerializeVoxels0x177a0d4, ReadString0x1424890,
ReadU7 0x14262d0, Quat.Pack0x16fed40 and Quat..cctor0x16feeac.
"""
from __future__ import annotations
from pathlib import Path
from dataclasses import dataclass
import struct,gzip,json,math,hashlib,collections
ROOT=Path(__file__).resolve().parents[3]
ROTATIONS=[v['xyzw'] for v in json.loads((ROOT/'integration/native/evidence/cardinal-rotations.json').read_text())['entries']]
class ArchiveError(ValueError):pass
class UnsupportedArchive(ArchiveError):pass
class Reader:
 def __init__(self,data):self.data=data;self.pos=0
 def take(self,count):
  if count<0 or self.pos+count>len(self.data):raise ArchiveError(f'Truncated at{self.pos}, need{count}')
  result=self.data[self.pos:self.pos+count];self.pos+=count;return result
 def value(self,fmt):return struct.unpack('<'+fmt,self.take(struct.calcsize('<'+fmt)))[0]
 def u7(self):
  value=0
  for shift in range(0,35,7):
   b=self.value('B');value|=(b&127)<<shift
   if b<128:
    if value>0xffffffff:raise ArchiveError('U7 exceeds UInt32')
    return value
  raise ArchiveError('Overlong U7')
 def string(self):return self.take(self.u7()).decode('utf-8')
def encode_u7(v):
 if not 0<=v<=0xffffffff:raise ArchiveError('U7 out of range')
 out=bytearray()
 while v>=128:out.append((v&127)|128);v>>=7
 out.append(v);return bytes(out)
def f32(x):return struct.unpack('<f',struct.pack('<f',x))[0]
def qmul(a,b):
 x,y,z,w=a;X,Y,Z,W=b
 return (w*X+x*W+y*Z-z*Y,w*Y-x*Z+y*W+z*X,w*Z+x*Y-y*X+z*W,w*W-x*X-y*Y-z*Z)
def legacy_euler_quaternion(degrees):
 # Unity2019.2 documents Euler order Z, X, Y.
 x,y,z=(v*math.pi/360 for v in degrees)
 qx=(math.sin(x),0,0,math.cos(x));qy=(0,math.sin(y),0,math.cos(y));qz=(0,0,math.sin(z),math.cos(z))
 return tuple(f32(v) for v in qmul(qy,qmul(qx,qz)))
def pack_quaternion(q):
 for i,other in enumerate(ROTATIONS):
  p=[f32(float(x)*float(y)) for x,y in zip(q,other)];dot=f32(p[3]+f32(p[2]+f32(p[0]+p[1])))
  if dot>=0.9375 or dot<=-0.9375:return i
 return 0
@dataclass(frozen=True)
class Voxel:
 voxel_type:int
 grid_position:tuple[int,int,int]
 packed_rotation:int
 dye_id:int=-1
 stored_rotation_byte:int|None=None
 legacy_euler_units:tuple[int,int,int]|None=None
 def document(self,index):
  return {'index':index,'voxel_type':self.voxel_type,'grid_position':list(self.grid_position),'packed_rotation':self.packed_rotation,'rotation_quaternion_xyzw':ROTATIONS[self.packed_rotation],'dye_id':self.dye_id,'legacy_euler_degrees':[v*3 for v in self.legacy_euler_units] if self.legacy_euler_units is not None else None}
@dataclass(frozen=True)
class Payload:
 version:int
 metadata_text:str
 game_mode:int
 voxels:tuple[Voxel,...]
 property_count_present:bool
 @property
 def metadata(self):return json.loads(self.metadata_text) if self.metadata_text else None
@dataclass(frozen=True)
class Archive:
 prefix_version:int
 thumbnail:bytes
 payload:Payload

def decode_payload(data):
 r=Reader(data);version=r.value('h')
 if not 6<=version<=9:raise UnsupportedArchive(f'Version{version} outside supplied6-9')
 text=r.string()
 if text:json.loads(text)
 mode=r.value('B');count=r.value('i')
 if not 0<=count<=65535:raise ArchiveError('Invalid original voxel count')
 voxels=[]
 for i in range(count):
  typ=r.value('H');position=tuple(r.value('h') for _ in range(3));stored=None;legacy=None
  if version<7:
   legacy=tuple(r.value('b') for _ in range(3));rotation=pack_quaternion(legacy_euler_quaternion([x*3 for x in legacy]))
  else:
   stored=r.value('B');rotation=stored&31
   if rotation>=24:raise ArchiveError(f'Invalid cardinal rotation at voxel{i}')
  dye=-1
  if version>=9:dye=((r.value('H')-1+32768)&65535)-32768
  voxels.append(Voxel(typ,position,rotation,dye,stored,legacy))
 tail=r.take(len(data)-r.pos)
 if tail not in (b'',b'\0\0\0\0'):raise UnsupportedArchive('Nonempty instance-property section not present in supplied28 archives')
 return Payload(version,text,mode,tuple(voxels),bool(tail))
def encode_payload(p):
 if not 6<=p.version<=9:raise UnsupportedArchive('Version outside verified6-9')
 text=p.metadata_text.encode('utf-8');out=bytearray(struct.pack('<h',p.version)+encode_u7(len(text))+text+struct.pack('<Bi',p.game_mode,len(p.voxels)))
 for v in p.voxels:
  out+=struct.pack('<H3h',v.voxel_type,*v.grid_position)
  if p.version<7:
   if v.legacy_euler_units is None:raise ArchiveError('Original legacy Euler bytes required')
   out+=struct.pack('<3b',*v.legacy_euler_units)
  else:
   q=v.stored_rotation_byte if v.stored_rotation_byte is not None and v.stored_rotation_byte&31==v.packed_rotation else v.packed_rotation;out+=struct.pack('<B',q)
  if p.version>=9:out+=struct.pack('<H',(v.dye_id+1)&65535)
 if p.property_count_present:out+=b'\0\0\0\0'
 return bytes(out)
def decode_uncompressed(data):
 r=Reader(data)
 if r.take(4)!=b'uga_':raise ArchiveError('Invalid UGA prefix')
 version=r.value('i');thumbnail=r.take(r.value('i'));payload_bytes=r.take(r.value('i'))
 if r.pos!=len(data):raise ArchiveError('Trailing archive bytes')
 payload=decode_payload(payload_bytes)
 if version!=payload.version:raise ArchiveError('Outer/inner version mismatch')
 return Archive(version,thumbnail,payload)
def encode_uncompressed(a):
 p=encode_payload(a.payload);return b'uga_'+struct.pack('<ii',a.prefix_version,len(a.thumbnail))+a.thumbnail+struct.pack('<i',len(p))+p

def decode_uga(data):
 try:raw=gzip.decompress(data)
 except Exception as ex:raise ArchiveError('Invalid gzip container') from ex
 return decode_uncompressed(raw)
def encode_uga(a):return gzip.compress(encode_uncompressed(a),mtime=0)

def export_all():
 out=ROOT/'integration/native/decoded/worlds';out.mkdir(parents=True,exist_ok=True);manifest=[]
 for source in sorted((ROOT/'extracted/assets/offline').glob('*.uga')):
  encoded=source.read_bytes();raw=gzip.decompress(encoded);a=decode_uncompressed(raw)
  assert encode_uncompressed(a)==raw,source.name
  assert decode_uga(encode_uga(a))==a,source.name
  p=a.payload;document={'source':source.name,'source_sha256':hashlib.sha256(encoded).hexdigest(),'format_version':p.version,'metadata':p.metadata,'metadata_text':p.metadata_text,'game_mode':p.game_mode,'voxel_count':len(p.voxels),'coordinate_system':'Original Unity; no Godot reflection applied','per_instance_property_count':0,'voxels':[v.document(i) for i,v in enumerate(p.voxels)]}
  target=out/(source.stem+'.json');target.write_text(json.dumps(document,separators=(',',':')));(out/(source.stem+'.jpg')).write_bytes(a.thumbnail)
  bounds=[[min(v.grid_position[i] for v in p.voxels),max(v.grid_position[i] for v in p.voxels)] for i in range(3)] if p.voxels else []
  manifest.append({'source':source.name,'source_sha256':document['source_sha256'],'version':p.version,'scene':(p.metadata or {}).get('scene'),'game_mode':p.game_mode,'voxel_count':len(p.voxels),'distinct_types':len(set(v.voxel_type for v in p.voxels)),'type_ids':sorted(set(v.voxel_type for v in p.voxels)),'bounds_grid':bounds,'decoded_json':target.name,'uncompressed_sha256':hashlib.sha256(raw).hexdigest(),'byte_exact_uncompressed_roundtrip':True,'gzip_redecode_equal':True})
 summary={'archives':len(manifest),'voxel_records':sum(x['voxel_count'] for x in manifest),'versions':dict(collections.Counter(x['version'] for x in manifest)),'roundtrip_failures':0,'records':manifest};(out/'manifest.json').write_text(json.dumps(summary,indent=2));print(json.dumps({k:v for k,v in summary.items() if k!='records'},indent=2))
if __name__=='__main__':export_all()
