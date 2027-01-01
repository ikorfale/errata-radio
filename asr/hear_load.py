import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly
def load(f):
    sr,x=wavfile.read(f); return resample_poly(x/32768,16000,sr).astype(np.float32)
