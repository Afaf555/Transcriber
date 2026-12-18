import numpy as np

from app.diarization import _get_pipeline
from app.transcription import get_model

print("Loading pyannote...")
_get_pipeline()
silence = np.zeros(16000, dtype=np.float32)
m = get_model()  # only the model chosen with ASR_MODEL
print(f"Loading {m.name}...")
m.ensure_loaded()
print(f"  test output: {m.transcribe(silence)!r}")
print("Model ready.")
