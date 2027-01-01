# SPDX-License-Identifier: GPL-3.0-only
"""Prepare pinned libraries and build nbt_carplay alone. No vehicle, package, or installer operations."""
from pathlib import Path
import argparse,hashlib,os,re,sys,subprocess,tarfile,json,datetime
HERE=Path(__file__).resolve().parent
TREE=Path(os.environ.get('M6_TREE',HERE.parents[1])).resolve()
CACHE=Path(os.environ.get('M6_CACHE',TREE.parent/'deps227')).resolve()
LIBS=CACHE/'local'
sys.path.insert(0,str(TREE/'scripts'))
import build_qnx as qnx, carplay_deps as deps, ffmpeg_qnx as av
deps.ROOT=av.ROOT=qnx.ROOT=CACHE
TLS='mbedtls-3.6.7'
TLS_SHA='a7e8bcbec0e6f761b4af24f25677626b35f762f68eef79c08677a363212d11f6'
BASE='ad47da27ae29faa440ef2311c4837b9ae23f5832'
def digest(b):return hashlib.sha256(b).hexdigest()
def require(ok,what):
    if not ok:raise SystemExit(what)
def toolcheck():
    status={'compiler_present':qnx.toolchain_ok(),'configuration_dir_present':qnx.license_ok()}
    print('QNX SDP 6.5 prerequisites:',status,flush=True)
    return all(status.values())
def getlibs():
    from urllib.request import urlopen
    LIBS.mkdir(parents=True,exist_ok=True)
    for n,t,c,u,_ in deps.DEPS:
        deps.checkout(n,t,c,u)
    a=LIBS/(TLS+'.tar.bz2')
    if not a.exists():
        with urlopen('https://github.com/Mbed-TLS/mbedtls/releases/download/'+TLS+'/'+a.name,timeout=90) as r: blob=r.read()
        require(digest(blob)==TLS_SHA,'Unrecognized TLS archive')
        a.write_bytes(blob)
    require(digest(a.read_bytes())==TLS_SHA,'TLS archive changed')
    av.checkout()
    av.yasm()
    print('Pinned dependency cache ready.',flush=True)
def checklibs():
    for n,t,c,u,_ in list(deps.DEPS)+[('ffmpeg',av.FFMPEG_TAG,av.FFMPEG_COMMIT,None,None)]:
        p=LIBS/(n+'-'+t)
        require((p/'.git').is_dir(),'Missing '+n)
        require(subprocess.check_output(['git','-C',str(p),'rev-parse','HEAD'],text=True).strip()==c,'Revision changed: '+n)
        require(not subprocess.check_output(['git','-C',str(p),'status','--porcelain']),'Dirty: '+n)
    require(digest((LIBS/(TLS+'.tar.bz2')).read_bytes())==TLS_SHA,'TLS digest')
    require(digest((LIBS/'yasm-1.3.0-win64.exe').read_bytes())==av.YASM_SHA256,'Assembler digest')
class Stage:
    def __init__(self,w):self.work=w;self.count=0
    def add(self,name,data):
        path=(self.work/name).resolve()
        require(self.work in path.parents,'Out of stage')
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_bytes(data)
        self.count+=1
def stage():
    checklibs()
    run=CACHE/('build-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    w=run/'work'
    w.mkdir(parents=True)
    st=Stage(w)
    # Package the app sources and their headers only. Use pristine TLS sources, with
    # the same three unsupported compiler/CPU optimizations off as on QNX x86.
    for f in (TREE/'src').rglob('*.h'):
        st.add(f.relative_to(TREE),f.read_bytes())
    for n in qnx.CARPLAY:
        f=(TREE/'src/carplay'/(n+'.c')).resolve()
        st.add(f.relative_to(TREE),f.read_bytes())
    with tarfile.open(LIBS/(TLS+'.tar.bz2')) as tf:
        for item in tf:
            if not item.isfile():continue
            require(item.name.startswith(TLS+'/') and '..' not in Path(item.name).parts,'Archive path')
            blob=tf.extractfile(item).read()
            if item.name.endswith('/include/mbedtls/mbedtls_config.h'):
                for option in ['MBEDTLS_AESNI_C','MBEDTLS_HAVE_ASM','MBEDTLS_PADLOCK_C']:
                    blob,n=re.subn(rb'^#define '+option.encode()+rb'[ \t]*$',b'/* Unsupported x86 assembly on QNX GCC 4.4 */',blob,flags=re.M)
                    require(n==1,'Unexpected configuration')
            st.add(item.name,blob)
    deps.add_carplay_deps(st)
    # ffmpeg_qnx includes this builder in its compiled-library cache key.
    recipe=CACHE/'scripts/build_qnx.py'
    template=(TREE/'scripts/build_qnx.py').read_bytes()
    recipe.parent.mkdir(parents=True,exist_ok=True)
    if not recipe.exists():recipe.write_bytes(template)
    require(recipe.read_bytes()==template,'FFmpeg builder cache changed')
    av.add_ffmpeg(st)
    for n in qnx.CARPLAY:require((w/'src/carplay'/(n+'.c')).is_file(),'source missing: '+n)
    print('Prepared',st.count,'files for',len(qnx.CARPLAY),'application units.',flush=True)
    print('Staging folder',run,flush=True)
    return run
def main():
    require(sys.flags.optimize==0,'Use standard Python mode')
    require(subprocess.check_output(['git','rev-parse','HEAD'],cwd=TREE,text=True).strip()==BASE,'Expected 227 branch at the recorded base commit')
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['fetch','prepare','check','build'])
    op=parser.parse_args().mode
    ready=toolcheck()
    if op=='check':checklibs();return 0 if ready else 3
    if op=='fetch':getlibs();checklibs();return 0
    if op=='build' and not ready:return 3
    run=stage()
    if op=='prepare':return 0
    # Only qcc can establish that the license is valid. No substitute if it fails.
    qnx.use_toolchain()
    out=run/'bin';out.mkdir()
    w=run/'work'
    with (run/'build.log').open('w',encoding='utf8') as log:
        b=qnx.Build(w,out,log,4)
        try:
            qnx.mbedtls(b)
            qnx.ffmpeg(b)
            tls=w/TLS
            qnx.carplay(b,['-I'+(tls/'include').as_posix()],[(tls/'library'/n).as_posix() for n in ['libmbedtls.a','libmbedx509.a','libmbedcrypto.a']])
        finally:b.pool.shutdown()
    f=out/'nbt_carplay'
    require(f.is_file() and f.read_bytes().startswith(b'\x7fELF\x01'),'No QNX application produced')
    print(f,digest(f.read_bytes()))
    return 0
if __name__=='__main__':sys.exit(main())
