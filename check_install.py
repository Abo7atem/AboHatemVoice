"""يتأكد إن كل شي مثبت، ويحمّل نماذج الذكاء الاصطناعي أول مرة."""
import numpy as np
import torch

import engine

print("GPU:", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "none (CPU)")
print("ffmpeg:", engine.ffmpeg_exe())
x = (np.random.randn(engine.SR * 2) * 0.01).astype(np.float32)
for name in ("mossformer", "deepfilter"):
    try:
        engine.denoise(x, name, 1.0)
        print("OK -", engine.ENGINES[name])
    except Exception as e:
        print("FAILED -", engine.ENGINES[name], "->", e)
        if name == "mossformer":          # المحرك الأساسي لازم يشتغل
            raise SystemExit(1)
print("OK - everything works")
