"""hearp.py v2|v3 THREADS: NVIDIA Parakeet TDT 0.6B on the same wavs (see hear.py)."""
import sys,glob,json,time,os
import numpy as np, onnxruntime as ort, onnx_asr
from hear_load import load
v,t=sys.argv[1],int(sys.argv[2]); so=ort.SessionOptions(); so.intra_op_num_threads=t; so.inter_op_num_threads=1
so.add_session_config_entry('session.intra_op.allow_spinning','0')
m=onnx_asr.load_model(f'nemo-parakeet-tdt-0.6b-{v}',quantization='int8',sess_options=so,providers=['CPUExecutionProvider'])
with open(f'heard-parakeet-{v}.jsonl','w') as o:
    for f in sorted(glob.glob('wav/*.wav')):
        s=time.time(); x=m.recognize(load(f),sample_rate=16000); o.write(json.dumps(dict(f=f,text=x,s=round(time.time()-s,2)))+'\n'); o.flush()
