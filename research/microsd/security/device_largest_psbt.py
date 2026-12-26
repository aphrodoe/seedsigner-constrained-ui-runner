import gc,binascii,time
from seedsigner.models.decode_qr import DecodeQR
good=open('psbt_10in.psbt','rb').read()
# a valid PSBT padded with unknown global fields up to the wanted size
def pad(n):
    out=[good[:5]]; left=n-len(good); i=0
    while left>0:
        k=min(left,8000); out.append(b'\x03\xf0'+bytes([i//256,i%256])+b'\xfd'+k.to_bytes(2,'little')+bytes(k)); left-=k+7; i+=1
    out.append(good[5:]); return b''.join(out)
for n in (20000,50000,75000,100000,150000):
    gc.collect(); t=time.ticks_ms()
    try:
        d=DecodeQR(); d.add_data(binascii.b2a_base64(pad(n)).decode().strip()); p=d.get_psbt() if d.is_complete else None; r='parsed %d inputs'%len(p.inputs) if p else 'rejected'
    except MemoryError as e: r='MemoryError'
    print(n,r,time.ticks_diff(time.ticks_ms(),t),'ms'); d=p=None
