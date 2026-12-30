"""Test a real image upload through the active worker API using a temporary profile."""
from pathlib import Path
import json,sys,time,threading,hashlib,tempfile,urllib.request as u,urllib.error
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'hardware/native')]
from bridge import build_server
from settings import NAME,decode

def run(profile):
 srv=build_server(profile)
 url=f'http://127.0.0.1:{srv.server_port}'
 def api(path,data=None,status=200):
  try:
   with u.urlopen(u.Request(url+'/api/'+path,data,{'Origin':url,'Content-Type':'image/png' if path=='qr' else 'text/plain'}),timeout=16) as r:
    assert r.status==status
    return r.read()
  except urllib.error.HTTPError as e:
   if e.code!=status:raise
   return e.read()
 def poll(condition,sec=16):
  t=time.monotonic();serial=0
  while time.monotonic()-t<sec:
   s=json.loads(api('state?after='+str(serial)))
   assert s['state'] in ('starting','running'),s
   if s['state']=='running' and s['frame']!=serial:
    serial=s['frame']
    h=hashlib.sha256(api('frame')).hexdigest()[:10]
    print(round(time.monotonic()-t,2),s['state'],s.get('scanner'),h,flush=True)
   if condition(s):return s
  raise TimeoutError(s)
 def press(seq):
  for key in seq:api('key',key.encode(),204);time.sleep(.56)
 thread=threading.Thread(target=srv.serve_forever,daemon=True)
 thread.start()
 try:
  path=profile/NAME
  srv.session.start();poll(lambda s:s['state']=='running',sec=32)
  photo=(ROOT/'tests/fixtures/FP2-A-RICH.png').read_bytes()
  print('outside',api('qr',photo,422).decode())
  press('mluodo');poll(lambda s:s['scanner'])
  print('invalid',api('qr',b'bad image input',422).decode())
  print('image',api('qr',photo).decode())
  poll(lambda s:not s['scanner'])
  time.sleep(.8)
  def check(expected):
   block=decode(path.read_bytes())
   pair=block[0x2e30],block[0x2c4c]
   print('observed',pair,flush=True)
   assert pair==expected
  check((3,0));press('o');check((3,0));press('ro');time.sleep(.5);check((2,1))
  api('restart',b'');poll(lambda s:s['state']=='running',sec=32)
  press('mrrd');check((2,1))
  print('guest frame',hashlib.sha256(api('frame')).hexdigest()[:10])
 finally:
  srv.shutdown();srv.session.close();srv.server_close();thread.join()
with tempfile.TemporaryDirectory(prefix='fp2-test-qr-') as td:
 run(Path(td))
