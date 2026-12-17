"""Audit both sides of activation at rising edges in ten separate VCDs."""
from pathlib import Path
import subprocess as sp
import tempfile
import csv
import sys
RAW='--raw' in sys.argv
from concurrent.futures import ThreadPoolExecutor

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'build'
OUT.mkdir(exist_ok=True)
run=Path(tempfile.mkdtemp(prefix='conv-raw-waves-' if RAW else 'conv-waves-',dir=OUT))
print(run,flush=True)
if not __debug__: raise RuntimeError('Do not run with -O')

def edges(path):
    scope=[]
    ids={}
    values={}
    keep={'tb':{'clk','sum'},'tb.dut':{'start','op','done','busy','bank','ram_wr_bank','wr_en','wr_addr','wr_data','raw_out'},
          'tb.dut.ops.conv':{'state','lane','pos'}}
    with path.open() as f:
        for line in f:
            parts=line.split()
            if not parts: continue
            tag=parts[0]
            if tag=='$scope': scope.append(parts[2])
            elif tag=='$upscope': scope.pop()
            elif tag=='$var' and parts[4] in keep.get('.'.join(scope),set()): ids[parts[3]]=parts[4]
            elif tag.startswith('#'):
                time=int(tag[1:])
                before=values.copy()
            elif not tag.startswith('$'):
                name=ids.get(parts[-1] if tag.startswith('b') else tag[1:])
                if name:
                    bit=tag[1:] if tag.startswith('b') else tag[0]
                    if name=='clk' and bit=='1' and before.get('clk')=='0':
                        yield time,before
                    values[name]=bit

def audit(k):
    d=run/f'sample_{k:04d}'
    d.mkdir()
    ref=ROOT/'data/test_vectors/int8'/d.name
    with (d/'test.log').open('w') as log:
        sp.run(['vvp',str(run/'tb'),f'+SAMPLE={k}'],cwd=d,stdout=log,stderr=sp.STDOUT,check=True)
    rows=[]
    active=False
    for t,v in edges(d/'conv.vcd'):
        if v.get('start')=='1':
            layer=len(rows)+1
            assert not active and layer in (1,2) and int(v['op'],2)==layer+4
            n,area,expected=(3456,576,20311) if layer==1 else (1024,64,13281)
            if RAW: expected=18583 if layer==1 else 13089
            acc=[int(a,16) for a in (ref/f'conv{layer}_acc.mem').read_text().split()]
            relu=[int(a,16) for a in (ref/f'relu{layer}.mem').read_text().split()]
            assert len(acc)==len(relu)==n
            a,w=set(),set()
            active=True
            launch=t
            cycles=0
        if active and v['busy']=='1': cycles+=1
        if v.get('state')=='101':
            assert active
            lane,pos=int(v['lane'],2),int(v['pos'],2)
            addr=lane*area+pos
            assert pos<area and addr<n and addr not in a and int(v['sum'],2)==acc[addr],(k,layer,t,addr)
            a.add(addr)
        if v.get('wr_en')=='1':
            addr=int(v['wr_addr'],2)
            assert active and v['bank']=='0' and v['ram_wr_bank']=='1'
            assert addr in a and addr not in w
            if RAW:
                assert int(v['raw_out'],2)==acc[addr],(k,layer,t,addr)
            else:
                assert int(v['wr_data'],2)==relu[addr],(k,layer,t,addr)
            w.add(addr)
        if v.get('done')=='1':
            assert active and len(a)==len(w)==n and cycles==expected and t-launch==(cycles+1)*20000
            rows.append([k,layer,len(a),len(w),cycles,launch//1000,t//1000])
            active=False
    assert not active and len(rows)==2
    return rows

tb=(ROOT/'tb/tb_conv_icb.sv').read_text()
tb=tb.replace('../build/conv.vcd','conv.vcd').replace('../data/',str(ROOT/'data')+'/')
tb=tb.replace('for(sample_id=0;sample_id<10;sample_id++) begin','if (!$value$plusargs("SAMPLE=%d",sample_id)) $fatal(1); begin')
if RAW:
    tb=tb.replace('dut.wr_data!==gold[dut.wr_addr]','dut.raw_out!==sums[dut.wr_addr]').replace('20311:13281','18583:13089').replace('acc+relu','raw INT32')
(run/'tb.sv').write_text(tb)
sp.run(['iverilog','-g2012',*(['-DLENET_RAW_BENCH'] if RAW else []),'-s','tb','-o',run/'tb',*sorted((ROOT/'rtl/ip').glob('*.v')),run/'tb.sv'],check=True)
(run/'data').symlink_to(ROOT/'data')
with ThreadPoolExecutor(max_workers=4) as pool:
    groups=list(pool.map(audit,range(10)))
with (run/('raw_waves.csv' if RAW else 'waves.csv')).open('w') as f:
    writer=csv.writer(f,lineterminator='\n')
    writer.writerow(['sample','layer','acc','raw' if RAW else 'relu','busy','launch_ns','done_ns'])
    for rows in groups:writer.writerows(rows)
print('PASS 10 samples, both layers', 'INT32' if RAW else 'INT32 + ReLU')
