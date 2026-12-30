"""Execute unmodified camera-side image in isolated Cortex A53 CPU. No host calls, no passthrough."""
from firmware import *
import unicorn as u
from unicorn.arm64_const import *
from collections import deque
import capstone as cs
def run(n):
    app=parts(n)[1]
    base,=struct.unpack_from('<Q',app,64);base-=0x800
    _,length,src,dst,_,start,end=struct.unpack_from('<7Q',app,0x1130)
    assert base==0x4d3000000 and src+length<=base+len(app) and dst==0x4d7000000 and end<dst+0x1000000
    cpu=u.Uc(u.UC_ARCH_ARM64,u.UC_MODE_ARM)
    cpu.ctl_set_cpu_model(UC_CPU_ARM64_A53)
    cpu.mem_map(base,(len(app)+4095)&~4095)
    cpu.mem_write(base,app)
    cpu.mem_map(dst,0x1000000)
    cpu.mem_map(0x8400000,0x10000)
    cpu.reg_write(UC_ARM64_REG_PSTATE,0x3c5)
    faults=[]
    def mem(c,a,addr,s,v,d):
        faults.append((a,hex(addr),s))
        return False
    cpu.hook_add(u.UC_HOOK_MEM_INVALID,mem)
    print(n,'entry',hex(base),'EL',cpu.reg_read(UC_ARM64_REG_PSTATE)>>2&3,flush=True)
    try:cpu.emu_start(base,0,timeout=3000000,count=20000000)
    except u.UcError as e:print(e)
    pc=cpu.reg_read(UC_ARM64_REG_PC)
    print('PC',hex(pc),'faults',faults[:5], 'RAM init',cpu.mem_read(dst,length)==app[src-base:src-base+length], 'multicore ready',cpu.mem_read(0x840fff0,4)==bytes.fromhex('fecaefbe'))
    if base<=pc<base+len(app):
        print([(hex(op.address),op.mnemonic,op.op_str) for op in cs.Cs(cs.CS_ARCH_ARM64,cs.CS_MODE_ARM).disasm(cpu.mem_read(pc-8,20),pc-8)])
    return cpu
if __name__=='__main__':
    for n in EXPECTED:run(n)
