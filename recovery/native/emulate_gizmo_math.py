#!/usr/bin/env python3
"""Run selected ORIGINAL ARM64 methods in an isolated Unicorn runtime fixture.
Only Unity/IL2CPP initialization state and already-calculated statistic fields are
provided. No method instructions are patched. This does not emulate the game.
"""
import pathlib,json,io,struct,random,math
from elftools.elf.elffile import ELFFile
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM
from unicorn.arm64_const import *
r=pathlib.Path(__file__).resolve().parent.parent;b=(r/'extracted/lib/arm64-v8a/libil2cpp.so').read_bytes();elf=ELFFile(io.BytesIO(b));segments=[x for x in elf.iter_segments() if x['p_type']=='PT_LOAD'];u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
end=max(x['p_vaddr']+x['p_memsz'] for x in segments);u.mem_map(0,(end+4095)&~4095)
for x in segments:u.mem_write(x['p_vaddr'],x.data())
u.mem_map(0x10000000,0x100000);u.reg_write(UC_ARM64_REG_CPACR_EL1,3<<20)
def q(addr,v):u.mem_write(addr,struct.pack('<Q',v))
def f(addr,v):u.mem_write(addr,struct.pack('<f',v))
def fbits(v):return struct.unpack('<I',struct.pack('<f',v))[0]
def f32(v):return struct.unpack('<f',struct.pack('<f',v))[0]
# Model an already initialized IL2CPP type and cached aggregate stats.
u.mem_write(0x45e9000,b'\1'*4096)
q(0x435add8,0x10001000);q(0x10001000,0x10010000);q(0x100100b8,0x10011000)
q(0x10020128,0x10030000)
for off,v in {0x30:0.0,0x34:1.25,0x38:0.9,0x44:9.0,0x48:42.0,0x50:0.625,0x54:1.5,0x58:0.625,0x5c:1.5,0x64:0.5,0x68:0.75}.items():f(0x10011000+off,v)
s=json.loads((r/'native/output/script.json').read_text());methods={x['Name']:x['Address'] for x in s['ScriptMethod']}
configs={'top_speed':('get_topSpeed',0x60),'throttle_gain':('get_throttleGain',0x88),'top_speed_flight':('get_topSpeedFlight',0xb0),'throttle_gain_flight':('get_throttleGainFlight',0xb0),'wing_roll_gain':('get_wingRollGain',0x100)}
def run(method,args=()):
 u.reg_write(UC_ARM64_REG_SP,0x100ff000);u.reg_write(UC_ARM64_REG_X30,0x10000000);u.reg_write(UC_ARM64_REG_X0,0x10020000);u.reg_write(UC_ARM64_REG_X1,0)
 for i,v in enumerate(args):u.reg_write(UC_ARM64_REG_S0+i,fbits(v))
 u.emu_start(methods['u.Gizmo$$'+method],0x10000000,count=10000)
 assert u.reg_read(UC_ARM64_REG_PC)==0x10000000
 return struct.unpack('<f',struct.pack('<I',u.reg_read(UC_ARM64_REG_S0)))[0]
rng=random.Random(2402);norms=[-1.0,0.0,0.125,0.5,1.0,1.5]+[f32(rng.uniform(-2,2)) for _ in range(64)];cases=[]
for label,(method,off) in configs.items():
 for n in norms:
  f(0x10030000+off,n);result=run(method);cases.append({'function':label,'args':[n],'native_bits':f'{fbits(result):08x}','native_result':result,'method_address':hex(methods['u.Gizmo$$'+method])})
for speed,acc in [(6,6),(36,24),(45,42),(12,0),(-6,6)]+[(f32(rng.uniform(0.01,200)),f32(rng.uniform(-100,100))) for _ in range(70)]:
 result=run('ComputeDrag',[speed,acc]);cases.append({'function':'compute_drag','args':[speed,acc],'native_bits':f'{fbits(result):08x}','native_result':result,'method_address':hex(methods['u.Gizmo$$ComputeDrag'])})
p=r/'native/evidence/native-math-vectors.json';p.write_text(json.dumps({'source':'unmodified ARM64 instructions in Unicorn 2.1.4; initialized IL2CPP object fixture','scope':'six bounded numerical methods, not complete Gizmo physics','cases':cases},indent=2)+'\n');print('Emulated original methods:',len(cases),'cases');print('File:',p)
