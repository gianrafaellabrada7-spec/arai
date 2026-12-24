import asyncio, sys, tempfile, inspect, time
from pathlib import Path
import numpy as np
from arai.voice.models import ModelStore, DOWNLOADS
from arai.voice import engines
import sherpa_onnx
print("diag: sherpa", sherpa_onnx.__version__, sys.version)
small = tuple(d for d in DOWNLOADS if "kws" in d.url or "vad" in d.url)
store = ModelStore(Path(tempfile.mkdtemp()), small)
import threading
store.install(lambda n: None, threading.Event())
d = np.fromfile("../scripts/speech/win.pcm", dtype=np.int16).astype(np.float32) / 32768
def go(name, w):
    t = time.time()
    print("diag:", name, [i / 16000 for i in range(0, len(d) - 1280, 1280) if w.hear(d[i:i + 1280])], round(time.time() - t, 2))
w = engines.WakeWord(store)
print("diag: file", store.path("keywords.txt").read_bytes())
go("as is", w)
store_write = Path.write_text
Path.write_text = lambda self, text, encoding=None: self.write_bytes(text.encode()) 
w = engines.WakeWord(store)
print("diag: file", store.path("keywords.txt").read_bytes())
go("LF", w)
