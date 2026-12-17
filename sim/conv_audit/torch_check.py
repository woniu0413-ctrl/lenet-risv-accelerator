"""Pass the folder printed by numeric.py. Does not modify exported weights."""
from pathlib import Path
import sys
import torch
import torch.nn.functional as F

if not __debug__: raise RuntimeError("Do not use -O")
torch.set_num_threads(1)
root=Path(__file__).resolve().parents[2]/'data'
samples=Path(sys.argv[1])
def read(path,bits=8):
    nums=[int(s,16) for s in path.read_text().split()]
    return torch.tensor([n-(1<<bits) if n>=1<<(bits-1) else n for n in nums],dtype=torch.int64)

def vectors(name,bits=8):
    return torch.stack([read(samples/f'sample_{k:04d}'/(name+'.mem'),bits) for k in range(100)])

pixels=(root/'c_eval/images.idx').read_bytes()[16:16+78400]
x=(torch.tensor(list(pixels),dtype=torch.int64).reshape(100,1,28,28)*127+127)//255
for l,ch,o in [(1,1,6),(2,6,16)]:
    def param(key,bits=32):
        return read(root/'weights/int8'/f'conv{l}_{key}.mem',bits)
    assert torch.equal(x.flatten(1),vectors('input' if l==1 else 'pool1'))
    w=param('weight',8).reshape(o,ch,5,5)
    b=param('bias')
    assert b.abs().max()+ch*25*128**2<2**31
    a=F.conv2d(x.double(),w.double(),b.double()).long()
    assert torch.equal(a.flatten(1),vectors(f'conv{l}_acc',32))
    m=param('multiplier')[None,:,None,None]
    s=param('shift')[None,:,None,None]
    y=((a.clamp_min(0)*m+((1<<s)>>1))>>s).clamp_max(127)
    assert torch.equal(y.flatten(1),vectors(f'relu{l}'))
    print('PASS',torch.__version__,'conv',l,'acc and relu',a.numel())
    if l==1: x=F.max_pool2d(y.double(),2,2).long()
