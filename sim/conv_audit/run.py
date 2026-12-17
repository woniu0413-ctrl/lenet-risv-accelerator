"""Isolated simulation of the ten exported samples, without editing the board project."""
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT/'data/test_vectors/int8'
OUT = ROOT/'build'
OUT.mkdir(exist_ok=True)
RUN = Path(tempfile.mkdtemp(prefix='conv-audit-',dir=OUT))
print(RUN, flush=True)

def change(file, old, new):
    text = file.read_text()
    if text.count(old)!=1:
        raise ValueError(f'Unexpected source in {file}: {old}')
    file.write_text(text.replace(old,new))

def run(cmd, cwd, log):
    with log.open("w") as f, log.with_suffix(".stderr").open("w") as err:
        try:
            sp.run(cmd,cwd=cwd,stdout=f,stderr=err,check=True,timeout=1200)
        except Exception:
            print(log,log.with_suffix(".stderr").read_text()[-650:],log.read_text()[-1100:],flush=True)
            raise

def prepare(mode):
    base=RUN/mode
    base.mkdir()
    for name in ['rtl','software','firmware/lenet/src','data/weights/int8','tools/makehex64']:
        shutil.copytree(ROOT/name,base/name)
    for file in (ROOT/'firmware/lenet/Debug').rglob('*'):
        if file.name=='makefile' or file.suffix=='.mk':
            dest=base/file.relative_to(ROOT)
            dest.parent.mkdir(exist_ok=True,parents=True)
            shutil.copy(file,dest)
    shutil.copy(ROOT/'tools/lenet_inputs.py',base/'tools')
    sim=base/'sim'
    sim.mkdir()
    for name in ['bench.cpp','bench_top.v','sim_sys_tb.sh','compile_bench.sh']:
        shutil.copy(ROOT/'sim'/name,sim)
    change(sim/'bench.cpp','if(line=="BENCH_OK")','if(line=="BENCH_OK" || line.substr(0,5)=="FULL=")')
    reg=base/'rtl/ip/lenet_icb_reg.v'
    # Observe the real write port at the sampling edge, outside processor timing.
    change(reg,'endmodule','''integer audit_file;
    initial audit_file=$fopen("writes.log","w");
    always @(posedge clk) if (rst_n && wr_en)
        $fdisplay(audit_file,"WRITE %0d %0d %0d %0d", op, ram_wr_bank, wr_addr, wr_data);
endmodule''')
    if mode=='raw':
        raw_variant(base)
    run(['bash','compile_bench.sh'],sim,base/'compile.log')
    return base

def raw_variant(base):
    # Select the explicit INT32 datapath in the RTL, with no hierarchical probes.
    change(base/'sim/compile_bench.sh','verilator --cc','verilator -DLENET_RAW_BENCH --cc')
    reg=base/'rtl/ip/lenet_icb_reg.v'
    change(reg,'ram_wr_bank, wr_addr, wr_data);','ram_wr_bank, wr_addr, raw_out);')
    h=base/'firmware/lenet/src/bench.h'
    t=h.read_text().replace('static int8_t ref[3456], got[3456];','static int32_t ref[576], got[576];')
    h.write_text(t[:t.index('static int measure(')]+(HERE/'raw_measure.inc').read_text())

def sample(mode,base,k):
    name=f'sample_{k:04d}'
    d=DATA/name
    root=base/name
    root.mkdir()
    for folder in ['firmware','tools','software']:
        shutil.copytree(base/folder,root/folder)
    (root/'data').mkdir()
    (root/'data/weights').symlink_to(base/'data/weights')
    sim=root/'sim'
    sim.mkdir()
    debug=root/'firmware/lenet/Debug'
    flag='LENET_FULL' if mode=='full' else 'LENET_BENCH'
    run(['make','all','CPPFLAGS=-D'+flag,'SAMPLE_DIR='+str(d)],debug,root/'make.log')
    ram=(debug/'ram.hex').read_text().splitlines()
    binary=(debug/'lenet.bin').read_bytes()
    if len(ram)!=2048 or b''.join(bytes.fromhex(r)[::-1] for r in ram)!=binary.ljust(16384,b'\0'):
        raise ValueError('image verification failed')
    digest=hashlib.sha256(binary).hexdigest()
    run([str(base/'sim/obj_dir/Vbench_top')],sim,root/'run.log')
    order=[5,0,6,1,2,3,4] if mode=='full' else [5,6]
    files=['pool1','pool2','relu3','relu4','fc3','relu1','relu2']
    if mode=='raw': files[5:]=['conv1_acc','conv2_acc']
    refs={op:[int(x,16) for x in (d/(files[op]+'.mem')).read_text().split()] for op in order}
    uart=[]
    seen=set()
    layer=0
    for line in ((root/'run.log').read_text()+'\n'+(sim/'writes.log').read_text()).splitlines():
        line=line.strip()
        if not line.startswith('WRITE '):
            if line: uart.append(line)
            continue
        op,bank,addr,value=map(int,line.split()[1:])
        if (op!=order[layer] or bank!=(1-layer%2 if mode=='full' else 1) or
            addr in seen or not 0<=addr<len(refs[op]) or
            value%(1<<(32 if mode=='raw' else 8))!=refs[op][addr]):
            raise ValueError((mode,name,line))
        seen.add(addr)
        if len(seen)==len(refs[op]):
            layer+=1
            seen.clear()
    if layer!=len(order) or seen or 'ICB_PASS' not in uart:
        raise ValueError((name,layer,uart))
    label=json.loads((d/'label.json').read_text())
    common=[k,label['label'],label['int8_prediction'],digest]
    if mode=='full':
        if uart[-1]!=f"FULL={label['int8_prediction']}":
            raise ValueError(uart)
        return [common+[int(uart[-1][-1]),sum(map(len,refs.values()))]]
    if uart[-1]!='BENCH_OK':
        raise ValueError(uart)
    rows=[]
    for l in (1,2):
        i=uart.index(f'CONV{l}')
        sw,kernel,total,busy=map(int,uart[i+1:i+5])
        if not 0<busy<=kernel<=total or sw<10*total:
            raise ValueError(uart)
        rows.append(common+[l,len(refs[4+l]),sw,kernel,total,busy,round(sw/total,4)])
    return rows

if __name__=='__main__':
    import sys
    for mode in sys.argv[1:] or ['fused','full','raw']:
        if mode not in ('fused','full','raw'): raise ValueError(mode)
        base=prepare(mode)
        with ThreadPoolExecutor(max_workers=10) as pool:
            groups=list(pool.map(lambda k:sample(mode,base,k),range(10)))
        if len({rows[0][3] for rows in groups})!=10: raise ValueError('Repeated firmware')
        with (RUN/(mode+'.csv')).open('w') as f:
            writer=csv.writer(f,lineterminator='\n')
            writer.writerow(['sample','label','int8','firmware_sha256']+(
                ['uart','writes'] if mode=='full' else
                ['layer','writes','c','kernel','total','busy','speedup']))
            for rows in groups: writer.writerows(rows)
        print(mode,'PASS',flush=True)
