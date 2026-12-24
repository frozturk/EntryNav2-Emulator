import sys,struct
s,d=sys.argv[1:3]; b=bytearray(open(s,'rb').read()); po,=struct.unpack_from('<I',b,28); n,=struct.unpack_from('<H',b,44)
for i in range(n):
    t,off,va,pa,fs,ms=struct.unpack_from('<6I',b,po+32*i)
    if t==3:
        print('loader was',bytes(b[off:off+fs])); new=b'/gl/ld.so\0'; assert len(new)<=fs; b[off:off+fs]=new.ljust(fs,b'\0')
open(d,'wb').write(b)
