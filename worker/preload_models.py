import numpy as np

from app.diarization import _get_pipeline
from app.transcription import MODELS

print("Loading pyannote...")
_get_pipeline()
silence = np.zeros(16000, dtype=np.float32)
for m in MODELS:
    print(f"Loading {m.name}...")
    m.ensure_loaded()
    print(f"  test output: {m.transcribe(silence)!r}")
print("All models ready.")
