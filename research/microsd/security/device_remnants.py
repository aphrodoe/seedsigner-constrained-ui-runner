import os,time
from src.hardware import microsd_mpy as m
SD=m.MicroSDManager
A=b'REMNANT-A-'+bytes(range(65,91))*20; B=b'REMNANT-B-'+bytes(range(65,91))*20
SD.write_file('zz_rem.psbt',A); SD.write_file('zz_rem.psbt',B)          # overwritten, as signed_tx.psbt is
with m._Mounted(writable=True): os.remove('/sd/zz_rem.psbt')             # then deleted
print('listed:', SD.list_files())
d=m._card(); buf=bytearray(512*32); found={}; t=time.ticks_ms(); n=0
for blk in range(0,60000,32):
    try: d.readblocks(blk,buf)
    except OSError: break
    n+=32
    for k in (b'REMNANT-A-',b'REMNANT-B-'):
        i=bytes(buf).find(k)
        if i>=0 and k not in found: found[k]=blk+i//512
    if len(found)==2 or time.ticks_diff(time.ticks_ms(),t)>50000: break
print('scanned',n//2,'KB in',time.ticks_diff(time.ticks_ms(),t),'ms; still on the card:',found)
