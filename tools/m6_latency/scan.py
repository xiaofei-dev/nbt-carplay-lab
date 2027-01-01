# SPDX-License-Identifier: GPL-3.0-only
"""Read local exported text only. Output contains counts, no file names or raw lines."""
import re,json,sys
from pathlib import Path

# Positive evidence only. Missing messages are not measurements of zero delay.
patterns={
 'usb_full_speed_12mbit':r'usb: interface \d+ is on a full-speed link',
 'unplug':r'usb: the iPhone was unplugged',
 'knob_final_dropped_max':r'nbt_knob: end forwarded=\d+ dropped=(\d+)',
 'event_warn_unanswered_max':r'airplay: event connection: (\d+) messages not answered yet',
 'event_send_timeout_ms_max':r'airplay: event connection: (?:a message|our answer) not taken in (\d+) ms',
 'screen_warn_fifo_ms_max':r"screen: the write into the decoder's FIFO took (\d+) ms",
 'ncm_tx_queue_full':r'ncm: send queue full',
 'ncm_final_send_errors_max':r'ncm: sender over: (\d+) send errors',
 'ncm_rx_overflow':r'ncm: receive buffer overflow',
 'm6_pending_max':r'm6cp: wheel .*?peakPending=(\d+)',
 'm6_wheel_hold_ms_max':r'm6cp: wheel .*?maxHoldMs=(\d+)',
 'm6_hid_call_ms_max':r'm6cp: wheel .*?maxHidCallMs=(\d+)',
 'm6_fifo_ms_max':r'm6cp: fifo .*?maxWriteMs=(\d+)',
 'm6_wheel_held_batches_window_max':r'm6cp: wheel .*?held=(\d+)',
 'm6_forced_batches_window_max':r'm6cp: wheel .*?forcedHeld=(\d+)',
 'm6_video_body_ms_max':r'm6cp: body .*?maxBodyMs=(\d+)',
 'm6_video_body_slow_window_max':r'm6cp: body .*?over32ms=(\d+)',
 'm6_fifo_slow_window_max':r'm6cp: fifo .*?over32ms=(\d+)',
 'm6_ncm_depth_max':r'm6cp: ncm .*?depth=(\d+)',
 'm6_ncm_queue_ms_max':r'm6cp: ncm .*?queueMs=(\d+)',
 'm6_ncm_send_ms_max':r'm6cp: ncm .*?sendMs=(\d+)',
 'm6_ncm_errors_window_max':r'm6cp: ncm .*?errors=(\d+)',
 'm6_ncm_packet_64':r'm6cp: ncm .*?packet=64\b',
 'm6_ncm_packet_512':r'm6cp: ncm .*?packet=512\b',
 'ncm_send_error':r'ncm: send of \d+ bytes: result ',
 'ncm_read_error':r'ncm: read ended without data:',
 'm6_decoder_stall_ms_max':r'screen: decoder FIFO stalled for (\d+) ms',
 'm6_fifo_cancel':r'screen: shutdown during FIFO write',
 'm6_rx_empty_errors_window_max':r'm6cp: rx .*?completeErrors=(\d+)',
 'm6_rx_submit_errors_window_max':r'm6cp: rx .*?submitErrors=(\d+)',
 'm6_rx_fast_retries_window_max':r'm6cp: rx .*?quick=(\d+)',
 'm6_rx_nominal_reduction_ms_window_max':r'm6cp: rx .*?cutMs=(\d+)',
 'video_stream_end':r'screen: stream ended after \d+ frames',
}
def scan(lines):
    rx={k:re.compile(v) for k,v in patterns.items()}
    found={}
    for line in lines:
        for key,pat in rx.items():
            m=pat.search(line)
            if not m: continue
            item=found.setdefault(key,dict(matches=0))
            item['matches']+=1
            if m.lastindex: item['max']=max(item.get('max',0),int(m[1]))
    return found
def check():
    s=scan(["usb: interface 1 is on a full-speed link (64-byte packets, 12 Mbit/s, not 480)",
            "dump person PRIVATE MAC phone address",
            "airplay: event connection: 28 messages not answered yet",
            "airplay: event connection: 22 messages not answered yet",
            "screen: the write into the decoder's FIFO took 1185 ms (44 bytes)",
            "m6cp: wheel t=345 batches=8 held=3 forcedHeld=1 peakPending=6 maxHoldMs=120 maxHidCallMs=12",
            "m6cp: fifo t=8080 writes=6 over32ms=2 maxWriteMs=41",
            "m6cp: body t=8042 frames=10 over32ms=3 maxBodyMs=116",
            "m6cp: ncm t=5 tx=1 depth=6 queueMs=12 sendMs=9 errors=3 packet=64",
            "m6cp: ncm t=8922 tx=990 depth=2 queueMs=15 sendMs=3 errors=0 packet=512",
            "ncm: sender over: 7 send errors, 0 frames dropped (queue full)"])
    assert 'PRIVATE' not in str(s) and len(s)==19
    assert s['m6_ncm_queue_ms_max']==dict(matches=2,max=15)
    assert s['m6_ncm_depth_max']['max']==6 and s['m6_ncm_send_ms_max']['max']==9
    assert s['m6_ncm_errors_window_max']['max']==3
    assert s['m6_video_body_ms_max']['max']==116
    assert s['m6_ncm_packet_512']==s['m6_ncm_packet_64']==dict(matches=1)
    assert not scan(['m6cp: ncm packet=640', 'm6cp: ncm packet=5120', 'm6cp: body maxBodyMs=?'])
    assert s['event_warn_unanswered_max']==dict(matches=2,max=28)
    assert s['m6_hid_call_ms_max']['max']==12 and s['m6_fifo_ms_max']['max']==41
    assert s['m6_pending_max']['max']==6 and s['m6_wheel_hold_ms_max']['max']==120
    assert s['screen_warn_fifo_ms_max']['max']==1185 and not scan([])
    r=scan(["m6cp: rx t=999 completeErrors=2 submitErrors=9 quick=1 cutMs=42",
            "screen: decoder FIFO stalled for 1004 ms, waiting for a clean frame"])
    assert r['m6_rx_fast_retries_window_max']==dict(matches=1,max=1)
    assert r['m6_rx_nominal_reduction_ms_window_max']['max']==42
    assert r['m6_decoder_stall_ms_max']['max']==1004
    print("OK")
if __name__=="__main__":
    if sys.argv[1:]==['--self-test']: check()
    elif len(sys.argv)>1:
        for i,path in enumerate(sys.argv[1:],1):
            with Path(path).open(encoding='utf-8',errors='replace') as f:
                print(json.dumps(dict(sample=i,observed_only=scan(f)),indent=2))
    else: print("python scan.py --self-test  |  python scan.py A.log B.log")
