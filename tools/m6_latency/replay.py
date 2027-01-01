# SPDX-License-Identifier: GPL-3.0-only
"""Replay stock and local M6 input logic using the checked out source. No USB or NBT."""
import json, os, pathlib, statistics, subprocess, tempfile, sys
P=pathlib.Path
root=P(__file__).resolve().parent
dev=root.parents[1]
reference=P(sys.argv[1]).resolve() if len(sys.argv)>1 else dev.parent/'upstream'
report=P(sys.argv[2]) if len(sys.argv)>2 else dev.parent/'results'
def run(cmd,wd):
    r=subprocess.run(cmd,cwd=wd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=90)
    data=r.stdout.decode("utf-8","replace")
    if r.returncode: raise RuntimeError((cmd,r.returncode,[l[:165] for l in data.splitlines() if "fail" in l or "WRONG" in l][:5],data[-440:]))
    return data

def build(home,label,stock,tail,join):
    vc=P(os.environ.get('M6_VCVARS',r'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvarsamd64_x86.bat'))
    if not vc.is_file(): raise SystemExit("Set M6_VCVARS to MSVC's vcvars batch file.")
    part=home/label/'carplay'
    part.mkdir(parents=True)
    for f in ('cp_input.c','cp.h','cp_location.h','cp_dr.h','test_input_host.c','../wifi/bt_address.h','cp_screen.c'):
        path=part/f
        path.parent.mkdir(exist_ok=True)
        local=dev/'src/carplay'/f
        data=(reference/'src/carplay'/f).read_bytes() if stock else local.read_bytes()
        path.write_bytes(data)
    for f in ('host.c','compat.h'): (part/f).write_bytes((root/f).read_bytes())
    for h in ('pthread.h','unistd.h','sys/select.h'):
        (part/h).parent.mkdir(exist_ok=True)
        (part/h).write_bytes(b'/* compat.h */\n')
    data=(part/'cp_screen.c').read_text(encoding='utf-8')
    begin='static int fifo_write(' if stock else 'static void fifo_stats('
    body=data[data.index(begin):data.index('/* with pause_hidden:')]
    if stock:
        old=data[data.index('            if (on)\n                fifo_write(annexb, on);'):data.index('            ++g_frames;')]
        assert 'fifo_write(aud, sizeof(aud));' in old
        body+='static void visible_frame(unsigned char* annexb,unsigned on,unsigned cap,const unsigned char* aud,unsigned len){\n'+old.replace('sizeof(aud)','len')+'}\n'
    else:
        assert 'visible_frame(annexb, on, annexb == body ? cap : out_cap, aud, sizeof(aud)))' in data
    (part/'fifo_probe.h').write_bytes((root/'fifo.h.in').read_text(encoding='utf8').replace('/*EXTRACT*/',body).encode())
    decoder=(reference/'src/android_auto/decoder/nbt_decoder.c').read_text(encoding='utf8')
    logic=decoder[decoder.index('static void nal_unit('):decoder.index('/* ---- the boot picture')]
    (part/'decoder_probe.h').write_bytes((root/'decoder.h.in').read_text(encoding='utf8').replace('/*DECODER*/',logic).encode())
    defines='' if label=='default' else f'/DM6_WHEEL_TAIL={tail} /DM6_JOIN_AUD={join}'+(' /DM6_WHEEL_SINGLE=1' if label=='single' else '')
    (part/'build.cmd').write_bytes((f'@call "{vc}" >nul\r\n@if errorlevel 1 exit /b 1\r\n@cl /nologo /I. /TC /utf-8 /std:c11 /O2 /D_CRT_SECURE_NO_WARNINGS /DSTOCK={stock} {defines} host.c /Fe:host.exe\r\n').encode())
    run(['cmd.exe','/d','/c','build.cmd'],part)
    output=run([str(part/'host.exe')],part)
    rows={k:[] for k in 'DFJWBP'}
    log=[]
    for l in output.splitlines():
        if l[:1] in rows and l[1:2]==' ':
            rows[l[0]].append(tuple(map(int,l.split()[1:])))
        else: log.append(l)
    assert "errors=0" in log and "all as intended" in log
    assert [len(x) for x in rows.values()]==[1201,15694,32000,500,30000,30000]
    return rows,dict(upstream_passed=sum(l.endswith(" ok") for l in log),single=4804,keys=25000,other=6,
        probes=[l for l in log if l.startswith(('select_','fifo_logs','frame_','reversal_','parser_'))])

def compare(a,b):
    assert len(a)==len(b) and all(x[:3]==y[:3] for x,y in zip(a,b))
    def changes(i):
        d=[y[i]-x[i] for x,y in zip(a,b)]
        return dict(faster=sum(v<0 for v in d),same=d.count(0),slower=sum(v>0 for v in d),
                    best_ms=min(d),worst_ms=max(d),mean_delta_ms=round(statistics.mean(d),3))
    return dict(n=len(a),max_wait=changes(3),last_turn=changes(6),peak_pending=max(t[4] for t in b),
                increased_reports=sum(x[5]<y[5] for x,y in zip(a,b)),
                extra_polls_max=max(y[7]-x[7] for x,y in zip(a,b)))
def main():
    baseline=run(['git','rev-parse','HEAD'],reference).strip()
    if baseline!='ad47da27ae29faa440ef2311c4837b9ae23f5832': raise ValueError('Expected pristine 227 in reference directory')
    run(['git','diff','--quiet','HEAD','--','src/carplay','src/android_auto/decoder/nbt_decoder.c'],reference)
    res={}
    with tempfile.TemporaryDirectory(prefix='cp227-') as td:
        for name,stock,tail,join in [('stock',1,0,0),('timing',0,0,0),('default',0,0,1),('single',0,0,1),('candidate',0,1,1)]:
            r,s=build(P(td),name,stock,tail,join)
            assert s['upstream_passed']==26
            assert s['probes'][1]=='select_spurious_read='+str(stock)
            assert 'frame_cases=20000 normal_write_calls='+str(10000 if join else 20000) in s['probes']
            assert 'parser_cases=832 frames_per_case=40' in s['probes']
            if stock: ref=r
            if name=='timing': assert r==ref
            if name=='default':
                assert r==ref
                assert s['probes'][0]=='reversal_wait=0'
            if name=='single':
                assert all(r[k]==ref[k] for k in 'FJBW')
            assert r['W']==ref['W']
            assert all(y[1]<=x[1] for x,y in zip(ref['D'],r['D']))
            s['extra_wait_ms_1_120']=statistics.mean(x[1]-x[0] for x in r['D'][1:121])
            for k in 'FJWBP': s[k]=compare(ref[k],r[k])
            res[name]=s
            if name in ('single','candidate'):
                report.mkdir(exist_ok=True,parents=True)
                import csv
                with (report/(name+'-replay.csv')).open('w',newline='') as f:
                    c=csv.writer(f)
                    c.writerow(['type','trial','interval','reply','service','old_peak','new_peak','old_last','new_last','old_reports','new_reports','old_checks','new_checks'])
                    for k in 'FJBP':
                        for i,(x,y) in enumerate(zip(ref[k],r[k])):
                            c.writerow([k,i,*x[:3],x[3],y[3],x[6],y[6],x[5],y[5],x[7],y[7]])
                print(name,'preload max wait test',s['P']['max_wait'])
    (report/'summary.json').write_bytes((json.dumps(res,indent=2)+'\n').encode())
if __name__=='__main__': main()
