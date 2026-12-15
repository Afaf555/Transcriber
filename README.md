# Титлови за рилови

Платформа што прима кратки видеа (рилови) со еден или двајца говорници, ги обработува во позадина
и враќа видео со залепени титлови: **говорник 1 – бело**, **говорник 2 – жолто**.

## Архитектура

```
React (3000) ──► Spring Boot API (8080) ──► Python worker (8000)
                      │   ▲                      │
                      │   └── PUT progress ──────┤
                      ▼                          ▼
                 PostgreSQL             споделен volume /data
                                    (uploads/, work/, outputs/)
```

Pipeline во worker-от (секое видео во своја нишка, `WORKER_CONCURRENCY` паралелно):

| Чекор | Статус | Што прави |
|---|---|---|
| 1 | `EXTRACTING_AUDIO` | MP4 → 16 kHz mono **FLAC** (ffmpeg) |
| 2 | `DIARIZING` | **PyAnnote** `speaker-diarization-3.1`, max 2 говорници → сегменти по говорник (спојување, отфрлање <0.3 s, сечење >20 s) |
| 3 | `TRANSCRIBING` | секој сегмент со сите три модели: Whisper large-v3-turbo MK (LoRA), Moonshine base MK, Moonshine tiny MK; се мери времето |
| 4 | `SELECTING_MODEL` | **LLM преку LiteLLM** ги оценува трите транскрипти (анонимно A/B/C) → квалитет; брзина = `1/(1+RTF)`; скор = 0.7·квалитет + 0.3·брзина. Без LLM → квалитетот е согласноста меѓу моделите (1 − WER). LLM потоа ги поправа очигледните правописни грешки |
| 5 | `RENDERING` | ASS титлови (бело/жолто, DejaVu Sans, кирилица) → ffmpeg burn-in |
| — | `FINISHED` / `FAILED` | видеото се симнува од `/api/videos/{id}/download` |

Зошто се сече на сегменти: Moonshine декодерот има лимит од 192 токени, а Whisper работи со прозорци од 30 s.
Сегментите од дијаризацијата се природни граници, а истовремено го даваат и говорникот за секој титл.

## Стартување

```bash
cp .env.example .env        # внеси HF_TOKEN (и опционално LLM)
docker compose up --build
```

- UI: http://localhost:3000
- Swagger: http://localhost:8080/swagger-ui.html

Првото видео ги симнува моделите (~2 GB, најмногу Whisper) во volume-от `models`. За да се симнат однапред:

```bash
docker compose exec worker python preload_models.py
```

### Hugging Face token
1. https://huggingface.co/settings/tokens → нов **Read** token
2. Прифати ги условите на `pyannote/speaker-diarization-3.1` и `pyannote/segmentation-3.0`
3. Стави го во `.env` како `HF_TOKEN=`

## API

| Метод | Патека | Опис |
|---|---|---|
| POST | `/api/videos` | multipart `files` (едно или повеќе видеа) |
| GET | `/api/videos` | листа со статус, напредок, избран модел |
| GET | `/api/videos/{id}` | детали + споредба на моделите + транскрипт |
| GET | `/api/videos/{id}/download` | видео со титлови (само `FINISHED`) |
| POST | `/api/videos/{id}/retry` | повторно за `FAILED` |
| DELETE | `/api/videos/{id}` | брише видео и фајлови |
| PUT | `/api/internal/videos/{id}/progress` | callback од worker-от |

## Развој без Docker

```bash
docker compose up db                                   # само Postgres на 5433
cd worker && pip install -r requirements.txt && \
  DATA_DIR=../data BACKEND_URL=http://localhost:8080 uvicorn app.main:app --port 8000
cd backend && mvn spring-boot:run                     # DATA_DIR=../data
cd frontend && npm install && npm run dev              # http://localhost:5173
```
Backend и worker мора да го гледаат истиот `data` директориум.

## Ограничувања (CPU)
- Whisper large-v3-turbo на CPU е бавен (RTF ≈ 1 или повеќе); Moonshine е многу побрз.
- Ако се рестартира worker-от додека работи, видеата во тек остануваат во статус што не завршил — избриши ги или прикачи ги повторно.
