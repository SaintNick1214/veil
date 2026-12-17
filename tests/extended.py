"""Generate a synthetic AVC+AAC fixture and test scaled three-panel playback offline."""
import os,tempfile,subprocess,sys
from pathlib import Path
with tempfile.TemporaryDirectory() as tmp:
    file=Path(tmp)/'motion.mp4'
    subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=1280x720:rate=30:duration=3',
        '-f','lavfi','-i','sine=frequency=530:duration=3','-c:v','libx264','-threads','2','-crf','10','-pix_fmt','yuv420p','-c:a','aac',str(file)],check=True)
    subprocess.run([sys.executable,str(Path(__file__).with_name('quality.py')),str(file)],check=True)
