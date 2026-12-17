"""Systematic Cauchy erasures for 24 data shards and up to 10 repair shards."""
import struct
from itertools import combinations
from functools import lru_cache
import numpy as np

W, H, N, K = 1920, 1080, 30, 24
LEVEL = np.array([72, 180], dtype=np.uint8)
HEADER = struct.Struct(">2sBIB")  # magic, cell pitch, segment, shard
CRC = struct.Struct(">I")
GRID = (8, 24)


def make_gf_tables():
    """GF(2^8), primitive polynomial x^8 + x^4 + x^3 + x^2 + 1."""
    exp, log = np.zeros(510, np.uint8), np.zeros(256, int)
    x = 1
    for i in range(255):
        exp[i] = exp[i + 255] = x
        log[x] = i
        x <<= 1
        if x & 256:
            x ^= 0x11D
    mul = exp[log[:, None] + log[None, :]]
    mul[:, 0] = 0
    mul[0] = 0
    inv = exp[255 - log]
    inv[0] = 0
    return mul, inv


MUL, INV = make_gf_tables()
# A systematic Reed-Solomon erasure code using a Cauchy parity matrix.
MAX_REPAIR = 10
GEN_ALL = np.vstack((np.eye(K, dtype=np.uint8),
                     INV[np.arange(K, K + MAX_REPAIR)[:, None] ^ np.arange(K)]))
# Compatibility: legacy nearest-bit repair uses the original 30-row code.
GEN = GEN_ALL[:N]


def generator(repair):
    if type(repair) is not int or not 0 <= repair <= MAX_REPAIR:
        raise ValueError('Expected 0 to 10 repair frames.')
    return GEN_ALL[:K + repair]


def invert(matrix):
    """Gauss-Jordan elimination in GF(256). No secret data in coefficients."""
    a = np.hstack([matrix, np.eye(len(matrix), dtype=np.uint8)])
    for col in range(len(a)):
        p = col + np.flatnonzero(a[col:, col])[0]
        a[[p, col]] = a[[col, p]]
        a[col] = MUL[INV[a[col, col]], a[col]]
        factor = a[:, col].copy()
        factor[col] = 0
        a ^= MUL[factor[:, None], a[col]]
    return a[:, len(a):]


def product(mat, shards):
    out = np.zeros((len(mat), shards.shape[1]), dtype=np.uint8)
    for i, row in enumerate(mat):
        if np.count_nonzero(row) == 1 and row.max() == 1:
            out[i] = shards[row.argmax()]
        else:
            out[i] = np.bitwise_xor.reduce(MUL[row[:, None], shards], axis=0)
    return out



H=np.hstack([GEN[24:],np.eye(6,dtype=np.uint8)])
COLS=[int.from_bytes(MUL[H[:,i],128>>j].tobytes(),'big') for i in range(30) for j in range(8)]
ONE={c:(i,) for i,c in enumerate(COLS)}
TWO={COLS[i]^COLS[j]:(i,j) for i,j in combinations(range(240),2)}

@lru_cache(None)
def pair_idx(n):
    return np.triu_indices(n,1)

def costed(syndrome,weight,depth):
    # Choose a basis among the least reliable bits first. Try up to depth
    # further deviations in the remaining, more reliable positions.
    basis={}
    pivots=[]; free=[]
    def reduce(x):
        mask=0
        while x:
            k=x.bit_length()-1
            if k not in basis:break
            v,f=basis[k]
            x^=v;mask^=f
        return x,mask
    for b in np.argsort(weight):
        x,m=reduce(COLS[b])
        if x:
            basis[x.bit_length()-1]=(x,m^(1<<len(pivots)))
            pivots.append(int(b))
        else:free.append(int(b))
    assert len(pivots)==48
    _,base=reduce(syndrome)
    delta=np.array([reduce(COLS[b])[1] for b in free],np.uint64)
    wf=weight[free]; wp=weight[pivots]
    masks=np.r_[np.uint64(base),delta^base]
    partial=np.r_[np.float32(0),wf]
    if depth==2:
        i,j=pair_idx(len(free))
        masks=np.r_[masks,delta[i]^delta[j]^base]
        partial=np.r_[partial,wf[i]+wf[j]]
    # Six lookup tables of 8 bits each for fast weighted bit costs.
    scores=partial.copy()
    for i in range(6):
        tab=np.zeros(256,dtype=np.float32)
        for k in range(8):
            tab[2**k:2**(k+1)]=tab[:2**k]+wp[i*8+k]
        scores+=tab[((masks>>(8*i))&255).astype(np.uint8)]
    n=int(scores.argmin())
    mask=int(masks[n])
    flips=[p for b,p in enumerate(pivots) if (mask>>b)&1]
    if n>len(free):
        k=n-len(free)-1
        ii,jj=pair_idx(len(free));flips+= [free[ii[k]],free[jj[k]]]
    elif n:flips+=[free[n-1]]
    return flips

def decode_group(softbits,depth=2,offset=1.0):
    rows=np.packbits(softbits>=0,axis=2).squeeze(2)
    synd=product(H,rows)
    bad=np.flatnonzero(synd.any(axis=0))
    changes=0
    for j in bad:
        s=int.from_bytes(synd[:,j].tobytes(),'big')
        flips=ONE.get(s) or TWO.get(s)
        if flips is None:
            flips=costed(s,np.abs(softbits[:,j,:]).ravel()+offset,depth)
        changes+=len(flips)
        for b in flips:rows[b//8,j]^=128>>(b%8)
    assert not product(H,rows).any()
    return rows,len(bad),changes
