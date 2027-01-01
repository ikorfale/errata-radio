"""hear_local.py FILE.wav ... (or - to read paths from stdin): what NVIDIA Parakeet TDT 0.6B v2 (CC-BY-4.0, int8 ONNX, runs on the CPU) hears. Run with ~/asr/venv/bin/python.
Prints one JSON line {"text": ...}. English only, on purpose: the station sings English, and on wordless singing it returns ''."""
import json, sys, os
os.environ.setdefault("HF_HUB_OFFLINE", "1")
import numpy as np, onnxruntime as ort, onnx_asr
from scipy.io import wavfile
from scipy.signal import resample_poly
so = ort.SessionOptions(); so.intra_op_num_threads = int(os.environ.get("ASR_THREADS", "1")); so.inter_op_num_threads = 1
m = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v2", quantization="int8", sess_options=so, providers=["CPUExecutionProvider"])
for f in (map(str.strip, sys.stdin) if sys.argv[1:] == ["-"] else sys.argv[1:]):
    sr, x = wavfile.read(f)
    print(json.dumps({"text": m.recognize(resample_poly(x / 32768, 16000, sr).astype(np.float32), sample_rate=16000)}), flush=True)
