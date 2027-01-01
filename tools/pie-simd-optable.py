# usage: pie-simd-optable.py <riscv32-esp-elf-objdump-xespv2p1 or -xespv2p2> out.json      SPDX-License-Identifier: MIT
# reads the riscv_opcodes table out of an objdump binary: name, operand format, match, mask
import sys,struct,json
def load(path):
    d=open(path,"rb").read(); shoff,=struct.unpack_from("<Q",d,40); n,=struct.unpack_from("<H",d,60)
    S=[struct.unpack_from("<IIQQQQIIQQ",d,shoff+i*64) for i in range(n)]
    al=[(s[3],s[4],s[5]) for s in S if s[2]&2 and s[1]!=8]
    def off(a):
        for va,o,sz in al:
            if va<=a<va+sz: return o+a-va
    def st(a):
        o=off(a)
        return None if o is None else d[o:d.index(b"\0",o)].decode("latin1")
    rel={}
    for s in S:
        if s[1]==4:
            for i in range(s[5]//24):
                o,info,add=struct.unpack_from("<QQq",d,s[4]+i*24)
                if info&0xffffffff==8: rel[o]=add&(2**64-1)
    def q(a): 
        if a in rel: return rel[a]
        o=off(a); return struct.unpack_from("<Q",d,o)[0] if o is not None and o+8<=len(d) else 0
    out=[]
    for va,o,sz in al:
        a=(va+7)&~7
        while a+8<=va+sz:
            p=q(a)
            if p and off(p):
                s=st(p)
                if s and s.startswith("esp.") and len(s)<60: out.append((a,s))
            a+=8
    return d,q,st,off,out
if __name__=="__main__":
    d,q,st,off,out=load(sys.argv[1]); R=[]
    for a,s in out:
        w=[q(a+8*i) for i in range(7)]; f=None
        for i in (1,2,3):
            t=st(w[i]) if off(w[i]) else None
            if t is not None and len(t)<60: f=(i,t); break
        R.append((hex(a),s,[hex(x) for x in w],f))
    print(len(R)); [print(r) for r in R[:6]]; json.dump(R,open(sys.argv[2],"w"))
