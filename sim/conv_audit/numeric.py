"""Independent integer oracle for fixed MNIST test indices 0..99 and isolated RTL tests."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import csv
import random
import sys
stress = "--stress" in sys.argv
import struct
import subprocess as sp
import tempfile

ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT/'data'
OUT=ROOT/'build'
OUT.mkdir(exist_ok=True)
run=Path(tempfile.mkdtemp(prefix='conv-edge-' if stress else 'conv-100-',dir=OUT))
print(run,flush=True)
if not __debug__: raise RuntimeError('Do not use -O')
def read(p,bits):
    return [n-(1<<bits) if n>=1<<(bits-1) else n for n in (int(v,16) for v in p.read_text().split())]
def params(layer):
    return [read(DATA/f'weights/int8/conv{layer}_{s}.mem',bits) for s,bits in
            [('weight',8),('bias',32),('multiplier',32),('shift',32)]]
weights=[params(i) for i in (1,2)]
images=(DATA/'c_eval/images.idx').read_bytes()
labels=(DATA/'c_eval/labels.idx').read_bytes()
assert struct.unpack('>IIII',images[:16])==(2051,10000,28,28)
assert struct.unpack('>II',labels[:8])==(2049,10000)
cases=['zero','min','max','alternating','checker','top_left','bottom_right','center','channel_ramp']+[f'random_{i}' for i in range(7)]
def pattern(k,l,h,ch):
    rng=random.Random(20261217+100*l+k)
    a=[]
    for c in range(ch):
        for y in range(h):
            for x in range(h):
                value=[0,-128,127,(-128 if x%2 else 127),(-128 if (x+y+c)%2 else 127),
                       127*int(x==y==c==0),-128*int(x==y==h-1 and c==ch-1),
                       127*int(x==y==h//2),((41*c+7*y+x)%256)-128]
                a.append(value[k] if k<len(value) else rng.randint(-128,127))
    return a
print(cases if stress else Counter(labels[8:108]),flush=True)
def oracle(k):
    folder=run/f'sample_{k:04d}'
    folder.mkdir()
    def save(name,vals,bits=8):
        f=folder/(name+'.mem')
        f.write_text(''.join(f'{v%(1<<bits):0{bits//4}X}\n' for v in vals))
        if not stress and k<10:
            assert read(DATA/'test_vectors/int8'/folder.name/f.name,bits)==vals,(k,name)
    x=[(pix*127+127)//255 for pix in images[16+784*k:16+784*(k+1)]]
    if not stress: save('input',x)
    for l,(h,ch) in enumerate([(28,1),(12,6)],1):
        if stress:
            x=pattern(k,l,h,ch)
            save('input' if l==1 else 'pool1',x)
        w,b,m,s=weights[l-1]
        a=[]; y=[]
        offsets=[c*h*h+u*h+v for c in range(ch) for u in range(5) for v in range(5)]
        for o,bias in enumerate(b):
            filt=list(zip(offsets,w[o*ch*25:(o+1)*ch*25]))
            for row in range(h-4):
                for col in range(h-4):
                    p=row*h+col
                    v=bias+sum(x[p+off]*weight for off,weight in filt)
                    assert -(1<<31)<=v<(1<<31)
                    a.append(v)
                    y.append(min(127,(max(0,v)*m[o]+((1<<s[o])>>1))>>s[o]))
        save(f'conv{l}_acc',a,32)
        save(f'relu{l}',y)
        if not stress and l==1:
            x=[max(y[p],y[p+1],y[p+24],y[p+25]) for p in range(len(y)) if p%2==0 and (p//24)%2==0]
            save('pool1',x)
    return folder

tb=(ROOT/'tb/tb_conv_icb.sv').read_text().replace('../data/test_vectors/int8/',str(run)+'/')
tb=tb.replace('$dumpvars(1,tb,dut,dut.ops.conv);','').replace('if(sample_id==0) $dumpoff;','')
tb=tb.replace('for(sample_id=0;sample_id<10;sample_id++) begin','if (!$value$plusargs("SAMPLE=%d",sample_id)) $fatal(1); begin')
(run/'tb.sv').write_text(tb)
(run/'data').symlink_to(DATA)
sp.run(['iverilog','-g2012','-s','tb','-o',run/'tb',*sorted((ROOT/'rtl/ip').glob('*.v')),run/'tb.sv'],check=True)
def test(k):
    d=oracle(k)
    log=sp.check_output(['vvp',run/'tb',f'+SAMPLE={k}'],cwd=d,text=True)
    (d/'test.log').write_text(log)
    for l,n,busy in [(1,3456,20311),(2,1024,13281)]:
        assert f'PASS sample={k} conv{l} acc+relu={n} cycles={busy}' in log,(k,log)
    return [k,cases[k] if stress else labels[8+k],3456,1024,'PASS']
with ThreadPoolExecutor(max_workers=5) as pool:
    rows=list(pool.map(test,range(len(cases) if stress else 100)))
with (run/('stress.csv' if stress else 'numeric.csv')).open('w') as f:
    writer=csv.writer(f,lineterminator='\n')
    writer.writerow(['sample','pattern' if stress else 'label','conv1_points','conv2_points','acc_and_relu'])
    writer.writerows(rows)
print('PASS',len(rows),'samples')
