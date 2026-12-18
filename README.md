# Титлови за рилови

Платформа што прима кратки видеа (рилови) со еден или двајца говорници, ги обработува во позадина
и враќа видео со залепени титлови: **говорник 1 – бело**, **говорник 2 – жолто**.

## Архитектура

```
React (3000) ──► Spring Boot API (8081) ──► Python worker (8000, само во Docker)
                      │   ▲                      │
                      │   └── PUT progress ──────┤
                      ▼                          ▼
           PostgreSQL (5434)            споделен volume /data
                                    (uploads/, work/, outputs/)
```

Видеото може да се прикачи како фајл или да се внесе линк од **YouTube, YouTube Shorts или TikTok**
(најмногу 5 минути, без плејлисти). Линковите се симнуваат со **yt-dlp** во посебен ред
(`DOWNLOAD_CONCURRENCY`, стандардно 3), па никогаш не чекаат на видеата што се обработуваат.

Pipeline во worker-от (секое видео во своја нишка, `WORKER_CONCURRENCY` паралелно):

| Чекор | Статус | Што прави |
|---|---|---|
| 0 | `DOWNLOADING` | само за линк: yt-dlp ги чита податоците (одбива плејлиста, видео во живо, подолго од `MAX_VIDEO_SEC` = 300 s), го зема насловот и го симнува видеото (mp4 до 1080p) → `QUEUED`. Ако не успее (приватно, бара најава, не постои), видеото е `FAILED` со порака на македонски |
| 1 | `EXTRACTING_AUDIO` | MP4 → 16 kHz mono **FLAC** (ffmpeg) |
| 2 | `DIARIZING` | **PyAnnote** `speaker-diarization-3.1`, max 2 говорници → кој зборува од–до. Деловите со говор (без оглед на говорникот) се спојуваат во делови за транскрипција (сечење >20 s на тивко место), за ниеден збор да не се пресече |
| 3 | `TRANSCRIBING` | **еден модел**, избран со `ASR_MODEL` (стандардно Whisper large-v3-turbo MK со LoRA); се мерат времето и RTF. Whisper дава и време за секој збор; секоја реченица (до точка или пауза) добива говорник според PyAnnote, а при преклоп предност има пократкиот дел (упадицата). Ако е зададен `LLM_MODEL`, LLM (преку LiteLLM) ги поправа само очигледните правописни грешки во титловите |
| 4 | `RENDERING` | ASS титлови (бело/жолто, DejaVu Sans, кирилица): нов титл при промена на говорник, пауза или по 42 знака; титлот се гледа од првиот збор до последниот + најмногу `SUBTITLE_END_PAD_SEC` (0,5 s) → ffmpeg burn-in. Moonshine нема време по збор, па таму титлот се дели рамномерно по сегментот како порано |
| — | `FINISHED` / `FAILED` | видеото се симнува од `/api/videos/{id}/download` |

## Зошто Whisper

Апликацијата користи само еден модел. Го избравме со тест на 10 дела од разговори на YouTube,
каде што трите модели ги споредивме со титловите на YouTube (автоматски, непроверени):

| Модел | WER | Време за 1 мин. видео |
|---|---|---|
| **Whisper large-v3-turbo (mk)** | **14,4 %** | ≈ 127 s |
| Moonshine base (mk) | 19,6 % | ≈ 21 s |
| Moonshine tiny (mk) | 20,6 % | ≈ 15 s |

Whisper прави најмалку грешки, иако е најбавен; видеата се обработуваат во позадина, па точноста е поважна.
Целиот извештај: [benchmark/izveshtaj.pdf](benchmark/izveshtaj.pdf) (како се повторува: [benchmark/README.md](benchmark/README.md)).
Тестот е направен со претходната верзија на дијаризацијата, па ново пуштање може да даде малку
поинакви сегменти и времиња.

Друг модел може да се избере со `ASR_MODEL` во `.env`: `whisper` (стандардно), `moonshine-base` или
`moonshine-tiny`. Се вчитува само избраниот модел. Кодот за сите три останува во
`worker/app/transcription.py`, бидејќи го користи и `benchmark/`.

Зошто се сече на сегменти: Moonshine декодерот има лимит од 192 токени, а Whisper работи со прозорци од 30 s.
Сегментите од дијаризацијата се природни граници, а истовремено го даваат и говорникот за секој титл.

## Стартување

```bash
cp .env.example .env        # внеси HF_TOKEN; ASR_MODEL=whisper; LLM_MODEL е опционален
docker compose up --build
```

| Сервис | Порта на компјутерот | Адреса |
|---|---|---|
| UI (React) | 3000 | http://localhost:3000 |
| Backend (Spring Boot) | 8081 (8080 во контејнерот) | http://localhost:8081/api/videos |
| Swagger | 8081 | http://localhost:8081/swagger-ui.html |
| PostgreSQL | 5434 (5432 во контејнерот) | `localhost:5434`, база/корисник/лозинка `reels` |
| Worker (FastAPI) | — (8000 само во Docker) | `http://worker:8000` од backend-от |

Првото видео го симнува избраниот модел и PyAnnote во volume-от `models`. За да се симнат однапред:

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
| POST | `/api/videos/link` | JSON `{"url": "..."}`: YouTube, Shorts или TikTok; веднаш враќа видео со статус `DOWNLOADING` |
| GET | `/api/videos` | листа со статус, напредок, модел |
| GET | `/api/videos/{id}` | детали: модел, време и RTF на транскрипцијата, транскрипт |
| GET | `/api/videos/{id}/download` | видео со титлови (само `FINISHED`) |
| POST | `/api/videos/{id}/retry` | повторно за `FAILED` (видео од линк повторно се симнува ако нема фајл) |
| DELETE | `/api/videos/{id}` | брише видео и фајлови |
| PUT | `/api/internal/videos/{id}/progress` | callback од worker-от |

## Развој без Docker

```bash
docker compose up db                                   # само Postgres на 5434
cd worker && pip install -r requirements.txt && \
  DATA_DIR=../data BACKEND_URL=http://localhost:8080 uvicorn app.main:app --port 8000
cd backend && DB_URL=jdbc:postgresql://localhost:5434/reels mvn spring-boot:run   # DATA_DIR=../data, порта 8080
cd frontend && npm install && npm run dev              # http://localhost:5173
```
Backend и worker мора да го гледаат истиот `data` директориум.

## Ограничувања (CPU)
- YouTube и TikTok често го менуваат начинот на кој се симнуваат видеата. Ако линковите престанат да работат, нова верзија на yt-dlp се зема со `docker compose build --no-cache worker`.
- Whisper large-v3-turbo на CPU е бавен (во тестот RTF ≈ 2,1, т.е. околу 2 минути за 1 минута видео); Moonshine е многу побрз, но греши повеќе.
- Ако се рестартира worker-от додека работи, видеата во тек остануваат во статус што не завршил — избриши ги или прикачи ги повторно.
