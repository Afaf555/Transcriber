import os

DATA_DIR = os.getenv("DATA_DIR", "/data")
BACKEND_URL = os.getenv("BACKEND_URL", "http://backend:8080")
HF_TOKEN = os.getenv("HF_TOKEN", "")

WORKER_CONCURRENCY = int(os.getenv("WORKER_CONCURRENCY", "2"))
# links are downloaded in their own queue, so they never wait for videos being processed
DOWNLOAD_CONCURRENCY = int(os.getenv("DOWNLOAD_CONCURRENCY", "3"))
MAX_VIDEO_SEC = int(os.getenv("MAX_VIDEO_SEC", "300"))
TORCH_THREADS = int(os.getenv("TORCH_THREADS", "2"))

DIARIZATION_MODEL = os.getenv("DIARIZATION_MODEL", "pyannote/speaker-diarization-3.1")
MAX_SPEAKERS = 2
# sliding-window step for pyannote (its default is 1.0 s; bigger = faster). 2.5 was ~2.5x faster
# but merged two speakers into one in an interview (1.6 s of 108 s for the second voice instead
# of 23.6 s); 1.5 and 2.0 did the same. Keep 1.0 unless speed matters more than colours.
DIARIZATION_STEP_SEC = float(os.getenv("DIARIZATION_STEP_SEC", "1.0"))

WHISPER_BASE = "openai/whisper-large-v3-turbo"
WHISPER_LORA = "vezilka-ai/vezilka-whisper-large-v3-turbo-mk-lora"
MOONSHINE_BASE = "vezilka-ai/vezilka-moonshine-base-mk"
MOONSHINE_TINY = "vezilka-ai/vezilka-moonshine-tiny-mk-lr5e-4"

# The one model the app uses: whisper (default, best in benchmark/), moonshine-base or moonshine-tiny
ASR_MODEL = os.getenv("ASR_MODEL", "whisper")

WHISPER_NUM_BEAMS = int(os.getenv("WHISPER_NUM_BEAMS", "1"))
# segments per Whisper generate() call
WHISPER_BATCH_SIZE = int(os.getenv("WHISPER_BATCH_SIZE", "4"))

MAX_SEGMENT_SEC = float(os.getenv("MAX_SEGMENT_SEC", "20"))
# shorter segments are mostly breaths/laughs and make the models hallucinate
MIN_SEGMENT_SEC = float(os.getenv("MIN_SEGMENT_SEC", "0.6"))
SEGMENT_PAD_SEC = 0.15
MERGE_GAP_SEC = 0.5

# Subtitles from Whisper word timestamps
SPEECH_GAP_SEC = 0.5  # pyannote turns (any speaker) closer than this are transcribed together
PHRASE_GAP_SEC = 0.4  # a pause this long ends a phrase; a phrase gets the speaker of most of it,
# but words that PyAnnote gives to the other speaker are split off when they last about
# SPEAKER_SPLIT_MIN_SEC and are at least SPEAKER_SPLIT_MIN_WORDS words. Shorter bits stay: PyAnnote
# often marks a short overlap of the other voice (0.2-0.7 s) where it is still the same speaker.
SPEAKER_SPLIT_MIN_SEC = 0.9
SPEAKER_SPLIT_MIN_WORDS = 3
CUE_GAP_SEC = 0.7     # a pause this long starts a new subtitle
# a subtitle stays at most this long after its last word is spoken
SUBTITLE_END_PAD_SEC = float(os.getenv("SUBTITLE_END_PAD_SEC", "0.5"))
MIN_CUE_SEC = 0.7     # shortest time a subtitle is shown (if the next one leaves room)

LLM_MODEL = os.getenv("LLM_MODEL", "")
LLM_CORRECT_TEXT = os.getenv("LLM_CORRECT_TEXT", "true").lower() == "true"
LLM_TIMEOUT_SEC = int(os.getenv("LLM_TIMEOUT_SEC", "45"))
