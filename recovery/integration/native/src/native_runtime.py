"""Isolated ARM64 IL2CPP fixture, executing the user-provided native bytes.
Only host allocation/metadata infrastructure is supplied; hooks are recorded.
"""
from pathlib import Path
import io,struct,json
from elftools.elf.elffile import ELFFile
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm64_const import *
ROOT=Path(__file__).resolve().parents[3]
class NativeRuntime:
 def __init__(self):
  self.blob=(ROOT/'extracted/lib/arm64-v8a/libil2cpp.so').read_bytes()
  elf=ELFFile(io.BytesIO(self.blob));segments=[s for s in elf.iter_segments() if s['p_type']=='PT_LOAD'];self.u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
  end=max(s['p_vaddr']+s['p_memsz'] for s in segments);self.u.mem_map(0,(end+4095)&~4095)
  for s in segments:self.u.mem_write(s['p_vaddr'],s.data())
  self.u.mem_map(0x10000000,0x4000000);self.cursor=0x10010000;self.stop=0x10000000;self.stack=0x13fff000
  self.u.reg_write(UC_ARM64_REG_CPACR_EL1,3<<20);self.hooks=[];self.call_counts={}
 def write(self,a,b):self.u.mem_write(a,b)
 def read(self,a,n):return bytes(self.u.mem_read(a,n))
 def alloc(self,n):
  result=self.cursor;self.cursor=(self.cursor+n+15)&~15
  if self.cursor>=0x13f00000:raise MemoryError('Fixture heap exhausted')
  return result
 def q(self,a,v=None):
  if v is None:return struct.unpack('<Q',self.read(a,8))[0]
  self.write(a,struct.pack('<Q',v))
 def i(self,a,v=None):
  if v is None:return struct.unpack('<I',self.read(a,4))[0]
  self.write(a,struct.pack('<I',v&0xffffffff))
 def reg(self,r,v=None):
  if v is None:return self.u.reg_read(r)
  self.u.reg_write(r,v)
 def array(self,n,size,data=None):
  a=self.alloc(32+n*size);self.i(a+24,n)
  if data is not None:self.write(a+32,data)
  return a
 def type_info(self,got,static_size=512):
  info=self.alloc(8);cls=self.alloc(0x200);stat=self.alloc(static_size);self.q(got,info);self.q(info,cls);self.q(cls+0xb8,stat);self.i(cls+0xe0,1);return cls,stat
 def hook(self,addr,name,fn):
  def callback(u,a,size,data):
   self.call_counts[name]=self.call_counts.get(name,0)+1
   fn(self);self.reg(UC_ARM64_REG_PC,self.reg(UC_ARM64_REG_X30))
  self.hooks.append(self.u.hook_add(UC_HOOK_CODE,callback,begin=addr,end=addr))
 def run(self,addr,args=(),fargs=(),stop=None,max_instructions=10000000):
  self.reg(UC_ARM64_REG_SP,self.stack);self.reg(UC_ARM64_REG_X30,self.stop)
  for index,value in enumerate(args):self.reg(UC_ARM64_REG_X0+index,value)
  for index,value in enumerate(fargs):self.reg(UC_ARM64_REG_S0+index,struct.unpack('<I',struct.pack('<f',value))[0])
  endpoint=self.stop if stop is None else stop
  self.u.emu_start(addr,endpoint,count=max_instructions)
  if self.reg(UC_ARM64_REG_PC)!=endpoint:raise RuntimeError(f'Native execution did not finish: PC={self.reg(UC_ARM64_REG_PC):#x}')
  return self.reg(UC_ARM64_REG_X0)
 def prepare_quaternions(self):
  self.write(0x45eaf55,b'\1'*4);self.type_info(0x428f6e8);_,stat=self.type_info(0x42beeb8)
  self.hook(0x12bb9c8,'IL2CPP array allocation',lambda r:r.reg(UC_ARM64_REG_X0,r.array(r.reg(UC_ARM64_REG_X1),16)))
  self.run(0x16feeac,stop=0x16ff408)
  self.quat_array=self.q(stat);self.quaternions=[list(struct.unpack('<4f',self.read(self.quat_array+32+16*i,16))) for i in range(24)]
  return self.quaternions
if __name__=='__main__':
 r=NativeRuntime();table=r.prepare_quaternions();records=[]
 for i,q in enumerate(table):
  packed=r.run(0x16fed40,fargs=q);r.run(0x16fec9c,args=[i]);out=[struct.unpack('<f',struct.pack('<I',r.reg(UC_ARM64_REG_S0+j)))[0] for j in range(4)]
  assert packed==i,(i,packed);assert out==q
  records.append({'index':i,'xyzw':q,'bits':[f'{x:08x}' for x in struct.unpack('<4I',struct.pack('<4f',*q))]})
 out=ROOT/'integration/native/evidence/cardinal-rotations.json';out.write_text(json.dumps({'source_native_cctor':'0x16feeac','native_pack':'0x16fed40','native_unpack':'0x16fec9c','count':24,'roundtrip_native_verified':True,'hooked_dependencies':r.call_counts,'entries':records},indent=2));print(out)
