"""Build browser meter from a local extracted v3.0.0 release and zig 0.13."""
import json,sys,subprocess,os,re,shutil
from pathlib import Path
root=Path(__file__).resolve().parent
src=Path(sys.argv[1]).resolve()
out=Path.cwd()/'zig-fit';out.mkdir(exist_ok=True)
os.chdir(out)
lib=src/'libvmaf'
model=json.loads((src/'model/vmaf_v0.6.1.json').read_text())['model_dict']
params,points=model['model'].split('\nSV\n')
params=dict(x.split(' ',1) for x in params.splitlines())
assert params['kernel_type']=='rbf' and params['svm_type']=='nu_svr'
vecs=[]
for row in points.splitlines():
    if not row.strip():continue
    v=row.split();items=[float(v[0])]+[0.]*6
    for x in v[1:]:
        i,a=x.split(':');items[int(i)]=float(a)
    vecs.append(items)
assert len(vecs)==int(params['total_sv'])
def arr(values):return json.dumps(values).replace('[','{').replace(']','}')
Path('support.h').write_text('static const char*names[]='+arr(model['feature_names'])+';\n'+
    'static const double intercepts[]='+arr(model['intercepts'])+',slopes[]='+arr(model['slopes'])+';\n'+
    'static const double gamma_rbf='+params['gamma']+',rho='+params['rho']+';\n'+
    'static const double sv[][7]='+arr(vecs)+';\n')
Path('config.h').write_text('#define ARCH_X86 0\n#define ARCH_AARCH64 0\n#define VMAF_FLOAT_FEATURES 0\n')
Path('single.h').write_text('''#include <time.h>
#include <pthread.h>
#define clock() ((clock_t)0)
#define pthread_mutex_init(...) (0)
#define pthread_mutex_destroy(...) (0)
#define pthread_mutex_lock(...) (0)
#define pthread_mutex_unlock(...) (0)
#define pthread_cond_wait(...) (0)
#define pthread_cond_init(...) (0)
#define pthread_cond_destroy(...) (0)
#define pthread_cond_signal(...) (0)
#define pthread_cond_broadcast(...) (0)
''')
features=(lib/'src/feature/feature_extractor.c').read_text()
features=re.sub(r'static VmafFeatureExtractor \*feature_extractor_list\[\] = \{.*?\};','static VmafFeatureExtractor *feature_extractor_list[] = { &vmaf_fex_integer_adm,&vmaf_fex_integer_motion,&vmaf_fex_integer_vif,NULL };',features,flags=re.S)
Path('features.c').write_text(features)
files=[lib/'src'/(n+'.c') for n in 'cpu mem log picture dict opt ref feature/feature_collector feature/alias feature/feature_name feature/integer_motion feature/integer_vif feature/integer_adm feature/common/alignment'.split()]
args=['zig','cc','-target','wasm32-wasi','-mexec-model=reactor','-O3','-msimd128','-ffp-contract=off','-D_GNU_SOURCE','-DNDEBUG','-fno-strict-aliasing','-include','single.h','-Wno-unused-value','-Wno-macro-redefined','-I.',*[f'-I{lib}/{p}' for p in ['include','src','src/feature','src/feature/common']],'-Wl,--strip-all',*['-Wl,--export='+e for e in ['setup','plane','measure','finish','read_score']],'-o',str(root.parent/'static/meter.wasm'),str(root/'meter.c'),'features.c',*map(str,files)]
subprocess.run(args,check=True)
