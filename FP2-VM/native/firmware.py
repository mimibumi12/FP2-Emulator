from pathlib import Path
import struct,hashlib,os
from firmware_bin import NAME, ORIGINAL, read_region
PROJECT=Path(__file__).resolve().parents[2]
OUTPUT=PROJECT/'output'
ANALYSIS=PROJECT.parent/'FP2-Analysis/output'
# Standalone Studio always uses the complete BIN. Keep the analysis tools usable in a checkout.
FULL=ANALYSIS/'FP2_V101_完整提取'
DEFAULT=next((p for p in (OUTPUT, FULL, ANALYSIS/'FP2_V101_重新提取',
                          OUTPUT/'FP2_V101_完整提取', OUTPUT/'FP2_V101_重新提取')
              if (p/'segments/1002.bin').is_file()), FULL)
ROOT=ORIGINAL if os.environ.get('FP2_STUDIO_BIN') else Path(os.environ.get('FP2_INPUT',DEFAULT))
EXPECTED={'0002':'cd3780fa9719ddfe3a49bb28a4a3df689211ff61e9a137ca9fdb204cb4738830','1002':'2f6ede5bb948256357e8e8faba8ad381f4362084d52c2b6cb49ef38bca0aaa08'}
RX_SHA='49eef35b976d194b6471705b7b6202b71c6f7d738cec2d72c5614f141b184f22'
ICON_SHA='fa708047c3581a361342ef0f6319c9cad3b9276db315aa919de206ecef5c5436'
STOCK={'1002':EXPECTED['1002'],'2000':RX_SHA,'3004':ICON_SHA}

def segment(n):
    package=os.environ.get('FP2_STUDIO_PACKAGE')
    if package:
        from firmware_store import read_segment
        return read_segment(Path(package),n)
    return original_segment(ROOT,n)

def original_segment(root,n):
    if root == ORIGINAL or (root/NAME).exists():
        return read_region(root/NAME,n,STOCK[n])
    expected=STOCK[n] if n in STOCK else EXPECTED[n]
    b=(root/'segments'/(n+'.bin')).read_bytes()
    if hashlib.sha256(b).hexdigest()!=expected:raise ValueError('Unrecognized input')
    return b

def image(n):
    b=segment(n)
    if not b.startswith(b'MILBEAUT'):raise ValueError('Unrecognized input')
    return b
def dtb(b):
    f=b[b.index(bytes.fromhex('d00dfeed')):]
    magic,size,off,names,reserved,ver,compat,cpu,ss,sz=struct.unpack_from('>10I',f)
    assert ver==17 and size<=len(f) and names+ss<=size
    tree={};stack=[];i=off
    while i<off+sz:
        token,=struct.unpack_from('>I',f,i);i+=4
        if token==1:
            end=f.index(0,i)
            stack.append(f[i:end].decode());i=(end+4)&~3
            tree['/'.join(stack)]={}
        elif token==2:stack.pop()
        elif token==3:
            length,key=struct.unpack_from('>II',f,i);i+=8
            tree['/'.join(stack)][f[names+key:f.index(0,names+key)].decode()]=f[i:i+length]
            i=(i+length+3)&~3
        elif token==9: break
        elif token!=4: raise ValueError(token)
    return tree
if __name__=='__main__':
    b=image('0002');tree=dtb(b)
    print('Device tree identical:',tree==dtb(image('1002')))
    for p,x in tree.items():
        if not p or p=='/chosen' or 'memory@' in p or 'memory'==p[1:]:
            print(p,{k:v if k in ('model','compatible','bootargs') else v.hex(' ',4) for k,v in x.items() if k in ('model','compatible','bootargs','reg')})
        elif 'reg' in x and 'compatible' in x:print(p,x['reg'].hex(' ',4)[:36],x['compatible'].split(b'\x00')[0].decode())
def parts(n):
    b=image(n); result=[];i=0
    while i<len(b):
        sig,kind,length=struct.unpack_from('<8sII',b,i)
        if sig!=b'MILBEAUT' or kind>>16!=len(result) or i+16+length>len(b):raise ValueError('unexpected part')
        result.append(b[i+16:i+16+length]);i+=16+length
    assert len(result)==6
    return result


def menu_text_only(program):
    """Can a verified custom 1002 use the stock SD monitor and IRQ protocol?"""
    # Inspect the original table only. A pointer in the imported program
    # must never be able to declare executable code to be a menu label.
    if os.environ.get('FP2_STUDIO_PACKAGE'):
        return False
    stock=parts('1002')[1]
    if len(stock)!=len(program):
        return False
    start,end=0xf323f8,0xfa5478
    if stock[:start]!=program[:start] or stock[end:]!=program[end:]:
        return False
    # resources/menus/all_languages.json, 1316 rows by 17 languages.
    # Skip shared literals, pointers into a suffix and format strings.
    offsets=sorted({p-0x4d3000000 for p in struct.unpack_from('<22372Q',stock,0x1035f00)})
    cursor=start
    for i,offset in enumerate(offsets):
        if not start<=offset<end:
            continue
        stop=stock.index(0,offset)
        if stop>=offsets[i+1] or (i and stock.index(0,offsets[i-1])>=offset):
            continue
        if stock[cursor:offset]!=program[cursor:offset]:
            return False
        before,after=stock[offset:stop],program[offset:stop]
        if before!=after:
            try:
                if b'%' in before or b'%' in after or not after.decode('utf8').isprintable():
                    return False
            except UnicodeDecodeError:
                return False
        cursor=stop
    return stock[cursor:end]==program[cursor:end]
