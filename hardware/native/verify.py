import gzip, hashlib, json, struct
from diagnose import check, HERE
from firmware import image, parts, EXPECTED, dtb, ROOT

def validate():
    a, b = [parts(n) for n in EXPECTED]
    assert [i for i,(x,y) in enumerate(zip(a,b)) if x!=y]==[1]
    assert dtb(a[4])==dtb(b[4])
    records=[]
    for n in EXPECTED:
        reader=json.loads((HERE/'results'/('rea-'+n+'.json')).read_text())
        assert reader['subject']['digest']['sha256']==EXPECTED[n]
        assert gzip.decompress(parts(n)[3])==(ROOT/'filesystems'/(n+'.cpio')).read_bytes()
        program=parts(n)[1]
        assert struct.unpack_from('<Q',program,64)[0]-0x800==0x4d3000000
        for offset,symbol in [(0x93840,b'IM_DISP_Get_Display_Interface'),(0xa18a8,b'IM_NoC_Disable_Range')]:
            label=struct.unpack_from('<Q',program,offset)[0]-0x4d3000000
            assert program[label:label+len(symbol)+1]==symbol+b'\0'
        for stage,profiles in [
            ('startup',{'minimal':'d151414','one-gic':'dffb400','display':'dff7800'}),
            ('app',{'minimal':'d000400','one-gic':'d0b0400','counter':'d14000c','clock':'d153000',
                    'timers':'e0000c0','pwm':'e002004','display':'16489100','emmc-reset':'1ba00200',
                    'emmc-host':'198100fc','noc':'14038060'})]:
            for profile,target in profiles.items():
                for rate in (['600','1200'] if stage=='app' and profile in ['display','noc'] else ['1200']):
                    rec=check(n,stage,profile,rate)
                    print(n,stage,profile,rate,rec['op'],rec['address'],rec['core'],rec['pc'],flush=True)
                    assert rec['address']=='0x'+target,rec
                    assert not set(rec['events'])-{'SVC'},rec
                    if stage=='app' and profile=='display':
                        assert rec['pc']=='0x4d3093804' and rec['op']=='read'
                    if profile=='noc':
                        assert rec['pc']=='0x4d30a1864' and rec['display_sample'][0]==('read','0x9100')
                    records.append(rec)
        assert hashlib.sha256(image(n)).hexdigest()==EXPECTED[n]
    print('PASS',len(records),'independent runs; original inputs unchanged. No camera menu frame claimed.')
    (HERE/'results'/'runs.json').write_text(json.dumps(records,indent=2)+'\n')
if __name__=='__main__':validate()
