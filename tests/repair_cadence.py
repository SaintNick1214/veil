"""Offline real carrier, wire metadata and authentication regression checks."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from dataclasses import replace
from unittest import TestCase,main
from argparse import ArgumentTypeError

import numpy as np
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import fec
import transport as t
from destinations.__main__ import repair_count
from destinations.grid import Proof,meta_for,geometry,recover
from odrm.format import Invalid

def source(records=2):
    return hashlib.shake_256(b'veil transport fixture').digest(records*96892-217)

def fixture(base,r,original,legacy=False,encoder='grid'):
    # AES-GCM associated data is generated from this exact version instead of
    # allowing new code to retime already-existing legacy data.
    n,w,cap=geometry(len(original),r)
    key=hashlib.sha256(b'only a test key').digest()
    ident=b'lab fixture only'
    aes=AESGCM(key)
    mode=None if legacy else r
    blocks=[]
    for s in range(n):
        data=original[s*cap:(s+1)*cap]
        blocks.append(aes.encrypt(s.to_bytes(12,'big'),struct.pack('>I',len(data))+data.ljust(cap,b'\0'),
                                   meta_for(ident,len(original),s,mode)))
    carrier=base/'carrier.mp4'
    t.make_carrier(carrier,n,(w,0),b''.join(blocks),lambda _:None,repair=r,encoder=encoder)
    proof=Proof(len(original),hashlib.sha256(original).hexdigest(),hashlib.sha256(carrier.read_bytes()).hexdigest(),ident,key,mode)
    return carrier,proof

class CadenceTest(TestCase):
    def test_generator_erases_up_to_all_ten_and_preserves_legacy_matrix(self):
        rng=np.random.default_rng(123)
        data=rng.integers(0,256,(24,113),dtype=np.uint8)
        for r in (0,1,2,3,6,10):
            gen=fec.generator(r)
            self.assertEqual(gen.shape,(24+r,24))
            encoded=fec.product(gen,data)
            for seed in range(8):
                present=np.flatnonzero(~np.isin(np.arange(24+r),rng.choice(24+r,r,replace=False)))
                np.testing.assert_array_equal(fec.product(fec.invert(gen[present]),encoded[present]),data)
        np.testing.assert_array_equal(fec.GEN,fec.generator(10)[:30])
        for r in (-1,11,2.5,True,None,'0'):
            with self.assertRaises((ValueError,t.Problem)):t.frame_count(r)
            with self.assertRaises(ValueError):fec.generator(r)
        for r in ('00','+2','2.0','-1','11',' 2','2 ',''):
            self.assertRaises(ArgumentTypeError,repair_count,r)
        self.assertEqual(repair_count('0'),0)

    def test_payload_header_strict_and_legacy(self):
        for n,mode,b,r in ((1,b'ODC3',0,6),(1,b'ODC2',201,6),(256,b'ODC4',0,6),
                           (255,b'ODC5',1,6),(1,b'ODC6',0,0),(1,b'ODC6',0,2),
                           (1,b'ODC7',201,6),(1,b'ODC7',201,10)):
            h=t.START.pack(mode,n,4038,b)+(bytes([r]) if mode in t.NEW_FORMATS else b'')
            size=len(h)+n*24*(4038+b)
            self.assertEqual(t.layout_info(h,size),(n,(4038,b),r,len(h)))
            self.assertRaises(t.Problem,t.layout_info,h,size-1)
            for bad in (b'ODC8'+h[4:],h[:4]+b'\0\0'+h[6:]):
                self.assertRaises(t.Problem,t.layout_info,bad,size)
            if mode in t.NEW_FORMATS:
                for bad in (h[:-1],h[:-1]+b'\x0b'):
                    self.assertRaises(t.Problem,t.layout_info,bad,size)
        h=t.START.pack(b'ODC6',36000,4038,0)+b'\x0a'
        self.assertRaises(t.Problem,t.layout_info,h,len(h)+36000*24*4038)

    def test_legacy_new_profiles_real_h264_and_tamper(self):
        original=source()
        for r,legacy,encoder in ((6,True,'grid'),(0,False,'grid'),(2,False,'grid'),
                                  (6,False,'grid'),(10,False,'grid'),(2,False,'classic')):
            with self.subTest(repair=r,legacy=legacy,encoder=encoder), tempfile.TemporaryDirectory() as d:
                d=Path(d)
                carrier,proof=fixture(d,r,original,legacy,encoder)
                p=d/'proof.odrg';proof.save(p)
                self.assertEqual(proof,Proof.read(p))
                frames=subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries',
                                                'stream=nb_frames','-of','csv=p=0',str(carrier)],text=True)
                self.assertEqual(int(frames),2*(24+r))
                target=d/'plain.mp4'
                out=recover(carrier,Proof.read(p),target)
                self.assertEqual(out['repairFrames'],r)
                self.assertEqual(target.read_bytes(),original)
                bad=d/'reject.mp4'
                with self.assertRaises((Invalid,InvalidTag,t.Problem)):
                    recover(carrier,replace(proof,repair=4 if r!=4 else 5),bad)
                self.assertFalse(bad.exists())
                save=p.read_text()
                for variant in (save.replace('"v":','"v": true, "v":',1),
                                save.replace('"v": 1','"v": 1, "repair": 6').replace('"v": 2','"v": 2, "repair": 6')):
                    x=d/'invalid.odrg';x.write_text(variant)
                    self.assertRaises(Invalid,Proof.read,x)

    def test_dual_native_new_default(self):
        n,widths=2,(1300,180)
        data=hashlib.shake_256(b'dual packed rows').digest(24*n*sum(widths))
        with tempfile.TemporaryDirectory() as x:
            d=Path(x);carrier=d/'dual.mp4'
            t.make_carrier(carrier,n,widths,data,lambda _:None,encoder='grid')
            report,recovered=t.extract(carrier,1920,1080,n,widths,lambda _:None,repair=t.DEFAULT_REPAIR)
            self.assertEqual(report['frames'],n*26)
            self.assertEqual(recovered,data)

    def test_cli_default_and_explicit_zero(self):
        for opts,r in (([],2),(['--repair-frames','0'],0)):
            with tempfile.TemporaryDirectory() as x:
                d=Path(x);s=d/'src';s.write_bytes(source(1));p=d/'owner.odrg';c=d/'carrier.mp4'
                result=subprocess.run([sys.executable,'-m','destinations','grid',str(s),'--proof',str(p),'--out',str(c),*opts],
                                      check=True,cwd=ROOT,capture_output=True,text=True)
                self.assertEqual(json.loads(result.stdout)['repairFrames'],r)
                self.assertEqual(Proof.read(p).repair_frames,r)

if __name__=='__main__':main()
