#!/usr/bin/env python3
"""Reference execution of original Grid methods. No original instructions patched.
IL2CPP class initialization state is supplied; imported C modf is a named host-libm fixture.
"""
from pathlib import Path
import sys, struct, json, io, hashlib, math, random
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'native/python'))
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import *
from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

binary = (ROOT/'extracted/lib/arm64-v8a/libil2cpp.so').read_bytes()
elf = ELFFile(io.BytesIO(binary))
segments = [s for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']
uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
uc.mem_map(0, (max(s['p_vaddr'] + s['p_memsz'] for s in segments) + 4095) & ~4095)
for segment in segments:
    uc.mem_write(segment['p_vaddr'], segment.data())
uc.mem_map(0x10000000, 0x200000)
uc.reg_write(UC_ARM64_REG_CPACR_EL1, 3 << 20)

def write_q(address, value): uc.mem_write(address, struct.pack('<Q', value))
def write_f(address, value): uc.mem_write(address, struct.pack('<f', value))
def f32(value): return struct.unpack('<f', struct.pack('<f', value))[0]
def bits(value): return struct.unpack('<I', struct.pack('<f', value))[0]
def s16(value): return (int(value) + 32768) % 65536 - 32768
def pack3(values): return sum((int(v) & 65535) << (16*i) for i, v in enumerate(values))
def unpack3(value): return [s16(value >> (16*i)) for i in range(3)]

# Initialized Grid, Unity Mathf and System.Math type fixtures, without metadata initialization.
for flag in [0x45eb2ed, 0x45eb2ee, 0x45eb2fb, 0x45fb4e9]: uc.mem_write(flag, b'\1')
for index, slot in enumerate([0x42f2350, 0x42baf48, 0x431f518]):
    ptr = 0x10010000 + index * 0x1000
    klass = ptr + 0x100
    write_q(slot, ptr); write_q(ptr, klass); write_q(klass + 0xb8, 0x10020000)

# Resolve the imported symbol at the observed PLT/GOT slot before using its fixture.
symbol = None
for section in elf.iter_sections():
    if section['sh_type'] not in ('SHT_RELA', 'SHT_REL'): continue
    symtab = elf.get_section(section['sh_link'])
    for relocation in section.iter_relocations():
        if relocation['r_offset'] == 0x43604b0:
            symbol = symtab.get_symbol(relocation['r_info_sym']).name
assert symbol == 'modf', symbol

def modf_fixture(machine, address, size, data):
    value = struct.unpack('<d', struct.pack('<Q', machine.reg_read(UC_ARM64_REG_D0)))[0]
    fraction, integral = math.modf(value)
    machine.mem_write(machine.reg_read(UC_ARM64_REG_X0), struct.pack('<d', integral))
    machine.reg_write(UC_ARM64_REG_D0, struct.unpack('<Q', struct.pack('<d', fraction))[0])
    machine.reg_write(UC_ARM64_REG_PC, machine.reg_read(UC_ARM64_REG_X30))
uc.hook_add(UC_HOOK_CODE, modf_fixture, begin=0xfbe800, end=0xfbe800)

METHODS = {
    'to_voxel_c': (0x1750fac, 0x1750fd8), 'from_voxel_c': (0x1750fd8, 0x1751034),
    'to_origin_relative': (0x1751034, 0x17510d8),
    'round_64_vector': (0x17510d8, 0x17511c4), 'round_64': (0x17511c4, 0x17511f4),
    'world_position_aligned_to_grid': (0x17522fc, 0x1752570)
}

def run(name, args, span=(50, 50), origin=1.0):
    uc.reg_write(UC_ARM64_REG_SP, 0x101ff000)
    uc.reg_write(UC_ARM64_REG_X30, 0x10000000)
    uc.reg_write(UC_ARM64_REG_X0, 0)
    uc.reg_write(UC_ARM64_REG_X1, 0)
    uc.mem_write(0x1002000c, struct.pack('<ii', *span))
    write_f(0x1002002c, origin)
    if name in ('to_voxel_c', 'from_voxel_c', 'to_origin_relative'):
        uc.reg_write(UC_ARM64_REG_X0, pack3(args))
    else:
        for register, value in zip([UC_ARM64_REG_S0, UC_ARM64_REG_S1, UC_ARM64_REG_S2], args):
            uc.reg_write(register, bits(value))
    uc.emu_start(METHODS[name][0], 0x10000000, count=10000)
    assert uc.reg_read(UC_ARM64_REG_PC) == 0x10000000
    if name in ('to_voxel_c', 'to_origin_relative'):
        return {'native_values': unpack3(uc.reg_read(UC_ARM64_REG_X0))}
    registers = [UC_ARM64_REG_S0] if name == 'round_64' else [UC_ARM64_REG_S0, UC_ARM64_REG_S1, UC_ARM64_REG_S2]
    return {'native_bits': ['%08x' % uc.reg_read(r) for r in registers]}

def main():
    rng = random.Random(1750)
    cases = []
    coordinates = [[x, y, z] for x in [-32768,-2049,-2048,-1,0,1,2047,32767] for y in [-32768,-1,0,1,32767] for z in [-32768,-2048,-1,0,1,32767]]
    coordinates += [[rng.randrange(-32768,32768) for _ in range(3)] for _ in range(300)]
    for args in coordinates:
        for name in ('to_voxel_c', 'from_voxel_c'):
            cases.append({'function': name, 'args': args, **run(name,args)})
    for span in [(5,5),(22,22),(50,50),(100,100),(420,420),(-5,-7),(21,41)]:
        for args in coordinates[:60]:
            cases.append({'function': 'to_origin_relative', 'args': args, 'span': span, **run('to_origin_relative',args,span=span)})
    values = [0.0,-0.0] + [f32((n + d)/64) for n in range(-20,21) for d in [-0.501,-0.5,-0.499,0,0.499,0.5,0.501]]
    values += [f32(rng.uniform(-100000,100000)) for _ in range(100)]
    for v in values:
        cases.append({'function':'round_64','args':[v], **run('round_64',[v])})
    for _ in range(150):
        args = [rng.choice(values) for _ in range(3)]
        cases.append({'function':'round_64_vector','args':args, **run('round_64_vector',args)})
    aligned = [[v,v,v] for v in [-10001,-10,-9,-8,-7,-2,-1,-0.0,0,1,2,3,8,9,10,10001]]
    aligned += [[f32(rng.uniform(-10000,10000)) for _ in range(3)] for _ in range(200)]
    for origin in (0.0,1.0):
        for args in aligned:
            cases.append({'function':'world_position_aligned_to_grid','args':args,'origin':origin, **run('world_position_aligned_to_grid',args,origin=origin)})
    out = ROOT/'integration/native/grid'; out.mkdir(exist_ok=True)
    fixture = {'source_sha256': hashlib.sha256(binary).hexdigest(), 'instruction_policy':'Original method instructions and Vector3 constructor unchanged.', 'fixture':'Initialized IL2CPP class state; C modf imported via host math.modf; finite inputs only. This is not complete game emulation.', 'methods':{k:{'rva':hex(a),'end':hex(b),'body_sha256':hashlib.sha256(binary[a:b]).hexdigest()} for k,(a,b) in METHODS.items()},'cases':cases}
    (out/'native_grid_vectors.json').write_text(json.dumps(fixture,indent=2)+'\n')
    md=Cs(CS_ARCH_ARM64,CS_MODE_ARM)
    (out/'grid_arm64.asm').write_text('\n'.join('\n'+name+'\n'+'\n'.join(f'{i.address:#x}: {i.mnemonic} {i.op_str}' for i in md.disasm(binary[a:b],a)) for name,(a,b) in METHODS.items())+'\n')
    print(json.dumps({'cases':len(cases),'methods':len(METHODS),'fixture':fixture['fixture']}))

if __name__ == '__main__': main()
