"""Create offline portable archives. Only allowlisted program files are included."""
from pathlib import Path
import argparse,sys,os,hashlib,zipfile,subprocess,shutil,tarfile,sysconfig
root=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(root/'packaging/codecs'))
import system_runtime
from bundle import PUBLIC,check as check_codecs,exe as codec_name
args=argparse.ArgumentParser()
args.add_argument('platform',choices=('linux','windows','macos'))
args.add_argument('--output',type=Path,default=root/'dist')
args.add_argument('--codecs',type=Path,required=True,help='verified output from packaging/codecs/bundle.py')
args.add_argument('--cache',type=Path,default=root/'build')
args.add_argument('--mingw-docs',type=Path,default=Path('/usr/share/doc'),help='Debian MinGW-w64 copyright directory for Windows bundles')
opt=args.parse_args()
if not __debug__:raise SystemExit("Packaging requires assertions to be enabled.")
kit=opt.codecs.resolve()
check_codecs(kit,opt.platform)
dest=opt.output.resolve();dest.mkdir(exist_ok=True,parents=True)
cache=opt.cache.resolve();cache.mkdir(exist_ok=True,parents=True)
static='admin/index.html admin/admin.js admin/sharing.js admin/admin.css admin/icons.svg analyze.js media-command.js app.css app.js client.js encode.js example-carrier.mp4 example.json example.png index.html keys.js mark.svg veil.svg meter.wasm orbit.mp4 media.js plan.js restored.mp4 settings.js vault.js share.js viewer-core.js receive.js vmaf-license.txt'.split()
server=('desktop_playback.py viewer/__init__.py viewer/build.py admin_checks.py owner_admin.py owner_media.py odrm/__init__.py odrm/imports.py odrm/files.py odrm/origins.py '
        'odrm/format.py odrm/http.py odrm/s3.py odrm/profiles.py destinations/__init__.py '
        'destinations/grid.py destinations/adapters.py portable.py server.py media.py watch.py fec.py stream.py transport.py').split()
vendor=['hash-wasm/dist/sha256.umd.min.js','hash-wasm/LICENSE','@fontsource/ibm-plex-mono/LICENSE',
        '@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-500-normal.woff2',
        '@fontsource-variable/manrope/files/manrope-latin-wght-normal.woff2','@fontsource-variable/manrope/LICENSE','mp4box/LICENSE']
for f in (root/'node_modules/mp4box/dist').glob('*.mjs'):
    if f.name.startswith(('mp4box.all.','styp-','rolldown-runtime-')):vendor.append('mp4box/dist/'+f.name)
assert 'mp4box/dist/mp4box.all.mjs' in vendor
vendor.extend('@noble/hashes/'+name for name in ('sha2.js','_md.js','_u64.js','utils.js','LICENSE'))
legal=('LICENSE','COVERED.txt','COMMERCIAL.md','THIRD_PARTY.md')


def copy(src,dst):
    dst.parent.mkdir(exist_ok=True,parents=True)
    assert src.is_file() and not src.is_symlink(),src
    shutil.copy2(src,dst)
    dst.chmod(0o755 if os.access(src,os.X_OK) else 0o644)

def files(path):
    for name in legal:copy(root/name,path/name)
    # Keep the original player files, not a build tied to one storage port.
    sys.path.insert(0, str(root))
    from viewer.build import PLAYER
    for f in PLAYER:copy(root/'viewer'/f,path/'viewer'/f)
    for f in static:copy(root/'static'/f,path/'static'/f)
    for f in vendor:copy(root/'node_modules'/f,path/'node_modules'/f)

def codecs(app):
    binary=codec_name(opt.platform)
    copy(kit/'tools'/binary,app/'tools'/binary)
    (app/'tools'/binary).chmod(0o755)
    for name in PUBLIC:
        copy(kit/'codec'/name,app/'codec'/name)
    check_codecs(app,opt.platform)

def python_licenses(site,folder):
    # Preserve package copyrights, required notices and the PyInstaller bootloader exception.
    licenses=folder/'licenses'
    for package in sorted(site.glob('*.dist-info')):
        if package.name.lower().startswith(('pip-','wheel-','setuptools-')):continue
        for f in package.rglob('*'):
            if f.is_file() and ('licenses' in f.parts or any(
                part in f.name.lower() for part in ('licen','notice','copying','copyright','authors'))):
                copy(f,licenses/package.stem/f.relative_to(package))
    # The MPL-covered certificate data and Python module are shipped verbatim too.
    for f in ('__init__.py','core.py','__main__.py','cacert.pem','py.typed'):
        copy(site/'certifi'/f,licenses/'certifi-source'/f)
    copy(root/'packaging'/(opt.platform+'-requirements.txt'),licenses/'python-requirements.txt')
    if opt.platform=='windows':
        copy(root/'packaging/windows-wheels.sha256',licenses/'windows-wheels.sha256')

def grid_encoder(app):
    cmd=[sys.executable,str(root/'grid/build.py'),'--output',str(app/'tools')]
    if opt.platform=='windows':cmd.append('--windows')
    subprocess.run(cmd,cwd=root,check=True)
    if opt.platform!='windows':
        filters=subprocess.check_output([str(app/'tools/ffmpeg'),'-hide_banner','-bsfs'],text=True)
        if 'setts' not in filters.split():raise SystemExit('The bundled FFmpeg needs the setts bitstream filter.')

def docs(path):
    for name in legal:copy(root/name,path/name)
    copy(root/'node_modules/@noble/hashes/LICENSE',path/'licenses/noble-hashes.txt')
    copy(root/'grid/README.md',path/'grid/README.md')
    copy(root/'package-lock.json',path/'licenses/browser-packages.json')
    for name in ('codec-notices.txt','worker-LICENSE.txt','ffmpeg-license.txt','codec-build.json'):
        copy(kit/'codec'/name,path/'licenses'/name)
    for name,src in (
        ('hash-wasm','node_modules/hash-wasm/LICENSE'),
        ('mp4box','node_modules/mp4box/LICENSE'),
        ('vmaf','static/vmaf-license.txt')):
        copy(root/src,path/'licenses'/(name+'.txt'))
    copy(root/'grid/LICENSE-OpenH264.txt',path/'licenses/LICENSE-OpenH264.txt')
    if opt.platform=='linux':
        for f in ('numpy-linux.sh','numpy-build-tools.txt'):
            copy(root/'packaging'/f,path/'licenses'/f)
    if opt.platform=='windows':
        for component in ('mingw-w64-common','gcc-mingw-w64-base'):
            copy(opt.mingw_docs/component/'copyright',path/'licenses'/(component+'.txt'))
    # Use local links even when the archive is opened offline without a checkout.
    copy(root/'packaging/PORTABLE.md',path/'README.md')
    for name in ['packaging/NOTICES.md','packaging/GPL-3.0.txt','packaging/START.txt']:
        copy(root/name,path/Path(name).name)
    for d in ['@fontsource-variable/manrope','@fontsource/ibm-plex-mono']:
        for f in (root/'node_modules'/d).glob('LICENSE*'):copy(f,path/'licenses'/Path(d).name/f.name)
    for f in (root/'packaging/licenses').glob('*'):
        if f.name.endswith('-mac.txt') and opt.platform!='macos':continue
        if f.name.endswith('-debian.txt') and opt.platform=='macos':continue
        copy(f,path/'licenses'/f.name)

def unpack(z,dest):
    for item in z.infolist():
        if item.is_dir():continue
        f=(dest/item.filename).resolve()
        assert dest in f.parents
        f.parent.mkdir(parents=True,exist_ok=True)
        with z.open(item) as reader,f.open('wb') as writer:shutil.copyfileobj(reader,writer)

if opt.platform=='windows':
    py=cache/'python-3.12.10-embed-amd64.zip'
    assert hashlib.sha256(py.read_bytes()).hexdigest()=='4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3'
    folder=dest/'VEIL-Windows-x64'
    if folder.exists():raise SystemExit('Select an empty output folder.')
    runtime=folder/'runtime';app=folder/'app'
    with zipfile.ZipFile(py) as z:unpack(z,runtime)
    (runtime/'python312._pth').write_text('python312.zip\n.\nLib/site-packages\n../app\nimport site\n')
    deps=runtime/'Lib/site-packages'
    for line in (root/'packaging/windows-wheels.sha256').read_text().splitlines():
        digest,name=line.split()
        f=cache/'wheels'/name
        assert hashlib.sha256(f.read_bytes()).hexdigest()==digest
        with zipfile.ZipFile(f) as z:unpack(z,deps)
    codecs(app)
    python_licenses(deps,folder)
    for f in server:copy(root/f,app/f)
    grid_encoder(app);files(app);docs(folder)
    system_runtime.windows(folder)
    result=folder.with_suffix('.zip')
    with zipfile.ZipFile(result,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=7) as z:
        for f in sorted(folder.rglob('*')):
            if f.is_file():z.write(f,f.relative_to(dest))
    with zipfile.ZipFile(result) as z:assert z.testzip() is None
else:
    mac=opt.platform=='macos'
    assert (sys.platform,os.uname().machine)==(('darwin','arm64') if mac else ('linux','x86_64'))
    folder=dest/('VEIL-Mac-arm64' if mac else 'VEIL-Linux-x64')
    if folder.exists():raise SystemExit('Select an empty output folder.')
    build=cache/opt.platform;build.mkdir(exist_ok=True,parents=True)
    subprocess.run([sys.executable,'-m','PyInstaller','--onedir','--name','VEIL','--noupx',
        '--distpath',str(dest),'--workpath',str(build/'work'),'--specpath',str(build),
        '--collect-data','botocore','--collect-data','boto3','--collect-data','tzdata',
        '--collect-all','certifi','--collect-submodules','uvicorn','--hidden-import','anyio._backends._asyncio',
        '--exclude-module','tkinter','--exclude-module','pytest',
        str(root/'portable.py')],cwd=root,check=True)
    (dest/'VEIL').rename(folder)
    legacy=folder/'O-DRM'
    legacy.write_text('#!/bin/sh\nexec "$(dirname "$0")/VEIL" "$@"\n')
    legacy.chmod(0o755)
    app=folder/'_internal'
    if not mac:system_runtime.linux(app)
    if any('libquadmath' in p.name.lower() for p in app.rglob('*')):
        raise SystemExit('Unexpected libquadmath runtime. See packaging/BUILD.md for the isolated NumPy build.')
    codecs(app)
    grid_encoder(app);files(app);docs(folder)
    site=Path(sysconfig.get_paths()['purelib'])
    python_licenses(site,folder)
    copy(Path(sysconfig.get_path('stdlib'))/'LICENSE.txt',folder/'licenses/python-license.txt')
    if mac:
        launcher=folder/'Start VEIL.command'
        launcher.write_text('#!/bin/zsh\nset -eu\ncd "${0:A:h}"\nexec ./VEIL "$@"\n')
        launcher.chmod(0o755)
        copy(launcher,folder/'Start O-DRM.command')
        result=folder.with_suffix('.zip')
        subprocess.run(['/usr/bin/ditto','-c','-k','--norsrc','--keepParent',str(folder),str(result)],check=True)
        with zipfile.ZipFile(result) as z:assert z.testzip() is None
    else:
        result=folder.with_suffix('.tar.gz')
        with tarfile.open(result,'w:gz',compresslevel=7) as z:
            z.add(folder,arcname=folder.name)
print(result.name,result.stat().st_size,hashlib.sha256(result.read_bytes()).hexdigest(),flush=True)
