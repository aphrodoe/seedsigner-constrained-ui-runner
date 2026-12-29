import sys,os,vfs,random,time,io
class RB:
    def __init__(s,m): s.m=m
    def readblocks(s,b,buf):
        for i in range(len(buf)//512):
            k=b+i
            if k in s.m: buf[i*512:i*512+512]=s.m[k]
            elif (k+1)*512<=SZ: F.seek(k*512); buf[i*512:i*512+512]=F.read(512)
            else: raise OSError(5)
    def writeblocks(s,b,buf):
        for i in range(len(buf)//512):
            if (b+i+1)*512>SZ: raise OSError(5)
            s.m[b+i]=bytearray(memoryview(buf)[i*512:i*512+512])
    def ioctl(s,op,a): return SZ//512 if op==4 else 512 if op==5 else 0
F=open(sys.argv[1],'rb'); SZ=os.stat(sys.argv[1])[6]; seed=int(sys.argv[2]); T=int(sys.argv[3]); random.seed(seed)
OFF=[(0,90,6),(512,1024,1),(int(sys.argv[4]),1024,5),(int(sys.argv[5]),512,8)]
V=(0,1,2,3,0x7f,0x80,0xfe,0xff,0xe5,0x20,0x0f,0x10,0x40,0x41)
st={}; n=0; slow=0; t0=time.ticks_ms()
def count(k): st[k]=st.get(k,0)+1
while time.ticks_diff(time.ticks_ms(),t0)<T*1000:
    m={}; n+=1
    for _ in range(random.randint(1,8)):
        o,l,w=OFF[random.choice((0,0,1,2,2,3,3,3))]
        p=o+random.randrange(l); k=p//512
        if k not in m: F.seek(k*512); m[k]=bytearray(F.read(512))
        m[k][p%512]=random.choice(V) if random.random()<.6 else random.getrandbits(8)
    if len(sys.argv)>6: open(sys.argv[6],'wb').write(repr(m))
    t=time.ticks_ms()
    try:
        vfs.mount(RB(m),'/sd',readonly=(n%4!=0)); count('mounted')
        try:
            i=0
            for e in os.ilistdir('/sd'):
                i+=1
                if i>300: count('listing never ends'); break
                if e[1]==0x8000 and i<12:
                    try:
                        with open('/sd/'+e[0],'rb') as f: r=f.read(200000); count('read>file' if len(r)>=200000 else 'read')
                    except (OSError,MemoryError,UnicodeError) as x: count('read '+type(x).__name__)
            if n%4==0:
                try:
                    with open('/sd/s.tmp','wb') as f: f.write(b'x'*600)
                    os.rename('/sd/s.tmp','/sd/signed_tx.psbt'); count('wrote')
                except OSError: count('write OSError')
        except (OSError,UnicodeError,MemoryError) as x: count('list '+type(x).__name__)
        vfs.umount('/sd')
    except OSError: count('mount refused')
    except Exception as x: count('mount '+type(x).__name__)
    slow=max(slow,time.ticks_diff(time.ticks_ms(),t))
print(seed,n,'images, slowest ms',slow,st)
