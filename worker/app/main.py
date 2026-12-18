import logging
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI
from pydantic import BaseModel

from . import config
from .download import fetch
from .pipeline import process

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="Reels transcription worker")
executor = ThreadPoolExecutor(max_workers=config.WORKER_CONCURRENCY)
download_executor = ThreadPoolExecutor(max_workers=config.DOWNLOAD_CONCURRENCY)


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


class DownloadRequest(BaseModel):
    videoId: int
    url: str
    outputPath: str


def _queue_processing(video_id: int, path: str) -> None:
    executor.submit(process, video_id, path)


@app.post("/downloads", status_code=202)
def download(job: DownloadRequest):
    download_executor.submit(fetch, job.videoId, job.url, job.outputPath, _queue_processing)
    return {"accepted": True}


@app.get("/health")
def health():
    return {"status": "ok", "concurrency": config.WORKER_CONCURRENCY,
            "downloads": config.DOWNLOAD_CONCURRENCY}
