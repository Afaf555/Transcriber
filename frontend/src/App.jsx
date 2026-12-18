import { useEffect, useRef, useState } from "react";
import { api } from "./api";

const STATUS_LABELS = {
  UPLOADED: "Прикачено",
  DOWNLOADING: "Симнување",
  QUEUED: "Во редица",
  EXTRACTING_AUDIO: "Аудио (FLAC)",
  DIARIZING: "Дијаризација",
  TRANSCRIBING: "Транскрипција",
  SELECTING_MODEL: "Избор на модел",
  RENDERING: "Лепење титлови",
  FINISHED: "Finished",
  FAILED: "Неуспешно",
};

const isActive = (s) => !["FINISHED", "FAILED"].includes(s);

export default function App() {
  const [videos, setVideos] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [dragOver, setDragOver] = useState(false);
  const [openId, setOpenId] = useState(null);
  const [playing, setPlaying] = useState(null);
  const [link, setLink] = useState("");
  const [adding, setAdding] = useState(false);
  const inputRef = useRef(null);

  const refresh = () => api.list().then(setVideos).catch((e) => setError(e.message));

  useEffect(() => {
    refresh();
  }, []);

  const anyActive = videos.some((v) => isActive(v.status));
  useEffect(() => {
    if (!anyActive) return;
    const t = setInterval(refresh, 2000);
    return () => clearInterval(t);
  }, [anyActive]);

  const upload = async (fileList) => {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    setError("");
    setUploading(true);
    try {
      await api.upload(files);
      await refresh();
    } catch (e) {
      setError(e.message);
    } finally {
      setUploading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  };

  // only this button waits for the (short) request; uploads and other links stay available
  const addLink = async (e) => {
    e.preventDefault();
    const url = link.trim();
    if (!url) return;
    setError("");
    setAdding(true);
    try {
      await api.addLink(url);
      setLink("");
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setAdding(false);
    }
  };

  const act = (fn) => fn().then(refresh).catch((e) => setError(e.message));

  return (
    <main>
      <h1>Титлови за рилови</h1>
      <p className="sub">
        Прикачи едно или повеќе видеа или внеси линк (YouTube, Shorts, TikTok, до 5 минути).
        Секое се обработува во позадина: дијаризација (PyAnnote),
        транскрипција со еден модел (Whisper) и лепење титлови
        (<span className="spk1">говорник 1</span> / <span className="spk2">говорник 2</span>).
      </p>

      <label
        className={`drop ${dragOver ? "over" : ""}`}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => { e.preventDefault(); setDragOver(false); upload(e.dataTransfer.files); }}
      >
        <input ref={inputRef} type="file" accept="video/*" multiple hidden
               onChange={(e) => upload(e.target.files)} />
        {uploading ? "Се прикачува…" : "Повлечи видеа тука или кликни за избор (може повеќе)"}
      </label>

      <form className="link-row" onSubmit={addLink}>
        <input type="url" value={link} onChange={(e) => setLink(e.target.value)}
               placeholder="Линк од YouTube, YouTube Shorts или TikTok" aria-label="Линк од видео" />
        <button className="btn primary" type="submit" disabled={adding || !link.trim()}>
          {adding ? "Се додава…" : "Додади"}
        </button>
      </form>

      {error && <div className="error">{error}</div>}

      <table>
        <thead>
          <tr>
            <th>#</th><th>Видео</th><th>Статус</th><th>Напредок</th><th>Модел</th><th></th>
          </tr>
        </thead>
        <tbody>
          {videos.length === 0 && (
            <tr><td colSpan="6" className="empty">Сè уште нема видеа.</td></tr>
          )}
          {videos.map((v) => (
            <VideoRow key={v.id} v={v} open={openId === v.id}
                      onPlay={() => setPlaying(v)}
                      toggle={() => setOpenId(openId === v.id ? null : v.id)}
                      onRetry={() => act(() => api.retry(v.id))}
                      onDelete={() => act(() => api.remove(v.id))} />
          ))}
        </tbody>
      </table>
      {playing && <Player v={playing} onClose={() => setPlaying(null)} />}
    </main>
  );
}

function VideoRow({ v, open, toggle, onPlay, onRetry, onDelete }) {
  return (
    <>
      <tr>
        <td>{v.id}</td>
        <td className="name" title={v.sourceUrl ? `${v.originalFilename}\n${v.sourceUrl}` : v.originalFilename}>
          {v.sourceUrl && (
            <a className="src" href={v.sourceUrl} target="_blank" rel="noreferrer" title={v.sourceUrl}>🔗</a>
          )}
          {v.originalFilename}
        </td>
        <td><span className={`badge ${v.status}`}>{STATUS_LABELS[v.status] || v.status}</span></td>
        <td>
          <div className="bar"><div style={{ width: `${v.progress ?? 0}%` }} /></div>
          <div className="msg">{v.message}</div>
        </td>
        <td>{v.selectedModel || "—"}</td>
        <td className="actions">
          {v.status === "FINISHED" && (
            <>
              <button className="btn primary" onClick={onPlay}>Гледај</button>
              <a className="btn" href={`/api/videos/${v.id}/download`}>Симни</a>
              <button className="btn" onClick={toggle}>{open ? "Скриј" : "Детали"}</button>
            </>
          )}
          {v.status === "FAILED" && <button className="btn" onClick={onRetry}>Повтори</button>}
          {!isActive(v.status) && <button className="btn ghost" onClick={onDelete}>Избриши</button>}
        </td>
      </tr>
      {open && (
        <tr className="details">
          <td colSpan="6"><Details v={v} /></td>
        </tr>
      )}
    </>
  );
}

function Details({ v }) {
  const stats = Array.isArray(v.modelStats) ? v.modelStats : [];
  const transcript = v.transcript || [];
  // new videos have one entry; old ones (three models) keep all three -> show the chosen one
  const used = stats.find((s) => s.model === v.selectedModel) || stats[0] || {};
  return (
    <div className="details-grid">
      <div>
        <h3>Транскрипција</h3>
        <dl className="facts">
          <dt>Модел</dt><dd>{v.selectedModel || used.model || "—"}</dd>
          <dt>Време на транскрипција</dt><dd>{used.seconds != null ? `${used.seconds} s` : "—"}</dd>
          <dt>RTF</dt><dd>{used.rtf ?? "—"}</dd>
        </dl>
        {stats.length > 1 && (
          <p className="old-note">
            Старо видео: обработено со {stats.length} модели, избран е {v.selectedModel}.
          </p>
        )}
      </div>
      <div>
        <h3>Транскрипт ({v.speakerCount ?? "?"} говорници)</h3>
        <div className="transcript">
          {transcript.map((t, i) => (
            <p key={i} className={`spk${t.speaker}`}>
              <span className="time">{t.start.toFixed(1)}–{t.end.toFixed(1)}s</span> {t.text}
            </p>
          ))}
        </div>
      </div>
    </div>
  );
}

function Player({ v, onClose }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="modal" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <span className="name" title={v.originalFilename}>{v.originalFilename}</span>
          <button className="btn ghost" onClick={onClose}>✕</button>
        </div>
        <video src={`/api/videos/${v.id}/stream`} controls autoPlay playsInline />
        <div className="modal-foot">
          <span className="msg">Модел: {v.selectedModel} · говорници: {v.speakerCount ?? "?"}</span>
          <a className="btn primary" href={`/api/videos/${v.id}/download`}>Симни</a>
        </div>
      </div>
    </div>
  );
}
