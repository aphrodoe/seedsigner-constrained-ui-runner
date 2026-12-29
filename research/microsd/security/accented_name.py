import sys,os
src=open('fuzz_fat.py').read(); exec(src[src.index('class RB:'):src.index('F=open')])
F=open('base.img','rb'); SZ=os.stat('base.img')[6]; F.seek(33280); root=bytearray(F.read(512))
k=root.find(b'l\x00o\x00n\x00'); assert k>0; root[k:k+2]=b'\xe9\x00'   # long name now 'a éong name...'
class SDCard(RB):
    def __init__(s,**kw): RB.__init__(s,{65:root})
    def deinit(s): pass
class M: pass
M.SDCard=SDCard; sys.modules['machine']=M
code=open(sys.argv[1]).read().replace('os.uname().machine','"x with ESP32-S2"'); g={}; exec(code,g)
print('list_files:', g['MicroSDManager'].list_files())
