FROM python:3.11-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg libsndfile1 fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# video from links: yt-dlp + Deno (JavaScript runtime that yt-dlp needs for YouTube)
RUN pip install --no-cache-dir "yt-dlp[default]"
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno

COPY app ./app
COPY preload_models.py .

ENV HF_HOME=/models PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
