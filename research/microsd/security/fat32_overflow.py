import sys,os,vfs,struct
src=open('fuzz_fat.py').read(); i=src.index('class RB:'); j=src.index('F=open'); exec(src[i:j])
F=open('b32.img','rb'); SZ=os.stat('b32.img')[6]
F.seek(0); boot=bytearray(F.read(512)); print('real FAT size',struct.unpack_from('<I',boot,36)[0],'n_fats',boot[16],'sectors',struct.unpack_from('<I',boot,32)[0])
real=struct.unpack_from('<I',boot,36)[0]
def go(tag,fatsz,nf=2,tot=None,sig=True):
    b=bytearray(boot); struct.pack_into('<I',b,36,fatsz); b[16]=nf
    if tot is not None: struct.pack_into('<I',b,32,tot)
    m={0:b}; out=[]
    for ro in (True,False):
        try:
            vfs.mount(RB(m),'/sd',readonly=ro)
            try:
                L=[]
                for e in os.ilistdir('/sd'):
                    L.append((e[0][:12],e[3])); 
                    if len(L)>40: break
                out.append('mounted, %d entries, largest size %d'%(len(L),max([x[1] for x in L] or [0])))
                for n,_ in L[:6]:
                    try:
                        with open('/sd/'+n,'rb') as f: out.append('read %d'%len(f.read(65536)))
                    except (OSError,MemoryError) as x: out.append(repr(x))
                if not ro:
                    try:
                        with open('/sd/w.bin','wb') as f: f.write(b'x'*3000)
                        out.append('wrote')
                    except OSError as x: out.append('write '+repr(x))
            except Exception as x: out.append('list '+repr(x))
            vfs.umount('/sd')
        except OSError as x: out.append('mount refused')
    print(tag,out)
go('normal',real)
for fs in (0x80000000,0x80000000+real,0x80000000+real//2,0x80000001,0xFFFFFFFF,0x7FFFFFFF,0xC0000000+real):
    go(hex(fs),fs); go(hex(fs)+' max sectors',fs,2,0xFFFFFFFF)
