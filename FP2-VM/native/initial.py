from firmware import image
from unicorn import *
from unicorn.arm64_const import *
from collections import deque
for name in ('0002','1002'):
 b=image(name)
 uc=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
 uc.ctl_set_cpu_model(UC_CPU_ARM64_A53)
 uc.mem_map(0x8200000,0x400000)
 uc.mem_write(0x8200000,b[16:16+0x16000])
 uc.reg_write(UC_ARM64_REG_PSTATE,0x3cd)
 recent=deque(maxlen=8)
 def mem(u,a,addr,s,v,d):
    print('unmapped',a,hex(addr),s);return False
 uc.hook_add(UC_HOOK_MEM_INVALID,mem)
 uc.hook_add(UC_HOOK_BLOCK,lambda u,a,s,d:recent.append((hex(a),s)))
 try: uc.emu_start(0x8200000,0,timeout=2000000,count=200000)
 except UcError as e:print(e)
 print(name,hex(uc.reg_read(UC_ARM64_REG_PC)),recent)
