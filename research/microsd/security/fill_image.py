import sys,vfs,os
class RB:
    def __init__(s,p): s.f=open(p,'r+b'); s.n=os.stat(p)[6]//512
    def readblocks(s,b,buf): s.f.seek(b*512); s.f.readinto(buf)
    def writeblocks(s,b,buf): s.f.seek(b*512); s.f.write(buf); s.f.flush()
    def ioctl(s,op,a): return s.n if op==4 else 512 if op==5 else 0
vfs.mount(RB(sys.argv[1]),'/sd'); raw=open('a.psbt','rb').read()
for n in('a.psbt','a long name for a transaction.psbt','signed_tx.psbt','notes.txt'):
    with open('/sd/'+n,'wb') as f: f.write(raw)
os.mkdir('/sd/dir'); print(os.listdir('/sd')); vfs.umount('/sd')
