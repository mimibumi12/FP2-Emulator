from pathlib import Path
import tarfile,zipfile,re
path=Path(__file__).resolve().parents[2]/'.local/原厂资料/FP2_Open_Source_Software_v1.00.zip'
with zipfile.ZipFile(path) as z,tarfile.open(fileobj=z.open('v1.00/linux-4.19.124.tar.gz'),mode='r|gz') as f:
 for e in f:
  if e.isfile() and e.name.endswith(('.c','.h','.dtsi','.dts','.txt')) and any(x in e.name.lower() for x in ['milbeaut','m20v','socionext','sni_','ipcu','sni-','mlb','karine','sc2006','sn_']):
   a=f.extractfile(e).read()
   if e.name.endswith(('timer-milbeaut.c','clk-milbeaut.c','milbeaut_usio.c','reset-milbeaut.c','reset-milbeaut-karine.c','sdhci-milbeaut.c')):
    Path('.build',Path(e.name).name).write_bytes(a)
   for l in a.splitlines():
    if re.search(rb'(?:d14[0-9a-f]{4}|e006[0-9a-f]{3}|d150[0-9a-f]{3}|dff[0-9a-f]{4}|0xe000000|d130[0-9a-f]{3})',l,re.I):
     print(e.name.split('/')[-1],l.decode(errors='replace')[:140])
