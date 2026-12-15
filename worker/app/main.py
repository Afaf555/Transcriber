import logging
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI
from pydantic import BaseModel

from . import config
from .pipeline import process

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="Reels transcription worker")
executor = ThreadPoolExecutor(max_workers=config.WORKER_CONCURRENCY)


@app.on_event("startup")
def setup_torch():
    import torch
    torch.set_num_threads(config.TORCH_THREADS)


class JobRequest(BaseModel):
    videoId: int
    inputPath: str


@app.post("/jobs", status_code=202)
def submit(job: JobRequest):
    executor.submit(process, job.videoId, job.inputPath)
    return {"accepted": True}


@app.get("/health")
def health():
    return {"status": "ok", "concurrency": config.WORKER_CONCURRENCY}
