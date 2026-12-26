import gc,time,sys,os,binascii
import src.constrained_text_screens as b
from src.hardware import microsd_mpy as m
SD=m.MicroSDManager
b.clear_result_queue=lambda:None
shown=[]; b._show_message=lambda t,x,s: shown.append((t,x[:40]))
b._make_screen_builder=lambda n:(lambda c=None:None)
from seedsigner.models.decode_qr import DecodeQR
print(os.uname().machine); gc.collect(); print('free',gc.mem_free()); print('card',SD.list_files())
good=SD.read_file('psbt_1in.psbt')
def run(tag,name):
    fs=SD.list_files()
    if name not in fs: print('%-26s not listed'%tag); return
    b.poll_for_result=lambda:('button_selected',fs.index(name),'')
    d=DecodeQR(); del shown[:]; gc.collect(); t=time.ticks_ms()
    try:
        r=b._intercept_run_camera_scan(d); out='type=%s complete=%s'%(d.qr_type,d.is_complete)
        if d.is_psbt and d.is_complete:
            p=d.get_psbt(); out+=' psbt=%s'%(p if p is None else '%d in %d out'%(len(p.inputs),len(p.outputs)))
    except BaseException as e: out='RAISED %s: %s'%(type(e).__name__,str(e)[:60])
    print('%-26s %5d ms  %s %s  unmounted=%s'%(tag,time.ticks_diff(time.ticks_ms(),t),out,shown,'sd' not in os.listdir('/')))
def test(tag,data,name='zz_test.psbt'):
    SD.write_file(name,data); run(tag,name)
test('valid',good); test('empty file',b''); test('cut in half',good[:len(good)//2]); test('magic only',b'psbt\xff')
test('huge length field',b'psbt\xff\x01\x00'+b'\xff'*9); test('2 GB length field',b'psbt\xff\x01\x00\xfe\xff\xff\xff\x7f'+b'A'*50)
import random; random.seed(1)
test('random bytes',bytes(random.getrandbits(8) for _ in range(4000)))
test('not UTF-8',b'\xff\xfe\x00\x81'*20,'zz_test.txt')
test('seed words in a text file',b'abandon '*11+b'about','zz_test.txt'); test('settings text',b'settings::v1 name=x persistent=D','zz_test.txt')
bad={}
for i in range(150):
    d=bytearray(good)
    for _ in range(random.randint(1,4)): d[random.randrange(5,len(d))]=random.getrandbits(8)
    q=DecodeQR()
    try: q.add_data(binascii.b2a_base64(bytes(d)).decode().strip()); p=q.get_psbt() if q.is_complete else 0; k='none' if p is None else 'not complete' if p==0 else 'parsed'
    except BaseException as e: k=type(e).__name__
    bad[k]=bad.get(k,0)+1
print('150 mutated PSBTs',bad); gc.collect(); print('free',gc.mem_free())
def big(n):
    with m._Mounted(writable=True):
        with open('/sd/zz_big.psbt','wb') as f: f.write(b'psbt\xff'); f.seek(n-1); f.write(b'\0')
for n in (200000,700000,1500000,5000000): big(n); run('%d byte file'%n,'zz_big.psbt')
gc.collect(); print('free',gc.mem_free())
with m._Mounted(writable=True):
    for f in os.listdir('/sd'):
        if f.startswith('zz_'): os.remove('/sd/'+f)
print('card',SD.list_files())
