import io
import math
import re
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

import imageio_ffmpeg
from flask import Flask, jsonify, request, send_file, send_from_directory

from audio import MOODS, make_music_wav
from engine import PALETTES, PRESETS, RESOLUTIONS, AnimationEngine

BASE = Path(__file__).resolve().parent
OUTPUTS = BASE / "outputs"
UPLOADS = BASE / "uploads"
OUTPUTS.mkdir(exist_ok=True)
UPLOADS.mkdir(exist_ok=True)
AUDIO_EXTENSIONS = {"mp3", "wav", "ogg", "m4a", "flac", "aac", "opus"}
MAX_AUDIO_SIZE = 30 * 1024 * 1024

app = Flask(__name__)


@app.get("/")
def index():
    return send_file(BASE / "static" / "index.html")


@app.get("/api/config")
def config():
    return jsonify({
        "presets": [{"id": k, "label": v["label"], "palette": v["palette"]} for k, v in PRESETS.items()],
        "palettes": [{"id": k, "colors": v} for k, v in PALETTES.items()],
        "resolutions": RESOLUTIONS,
        "fpsChoices": [24, 30, 60],
        "moods": [{"id": k, "label": v["label"]} for k, v in MOODS.items()],
    })


@app.post("/api/preview")
def preview():
    try:
        engine = AnimationEngine(request.get_json(force=True))
    except (ValueError, TypeError):
        return jsonify({"error": "Paramètres invalides"}), 400
    return send_file(io.BytesIO(engine.render_preview_png()), mimetype="image/png")


JOBS = {}
JOBS_LOCK = threading.Lock()


def _run_job(job_id, params):
    job = JOBS[job_id]
    try:
        engine = AnimationEngine(params)
        is_gif = params.get("format") == "gif"
        total_frames = int(engine.duration * (min(engine.fps, 12) if is_gif else engine.fps))
        job["total"] = max(1, total_frames)
        progress = lambda done, total: job.update(done=done, total=total)
        with tempfile.TemporaryDirectory() as tmp:
            if is_gif:
                engine.render_gif(job["path"], progress_callback=progress)
            else:
                silent = Path(tmp) / "silent.mp4"
                engine.render_mp4(silent, progress_callback=progress)
                mood = params.get("music", "aucune")
                if mood == "perso":
                    audio_path = _resolve_upload(params.get("music_file", ""))
                    mux_user_audio(silent, audio_path, job["path"], engine.duration)
                elif mood != "aucune":
                    if mood not in MOODS:
                        raise ValueError(f"Ambiance musicale inconnue : {mood}")
                    wav = Path(tmp) / "music.wav"
                    make_music_wav(mood, engine.duration, wav, seed=engine.seed)
                    mux_audio(silent, wav, job["path"])
                else:
                    silent.replace(job["path"])
        ext = "gif" if is_gif else "mp4"
        job.update(status="done", url=f"/outputs/{job_id}.{ext}", seconds=round(time.time() - job["start"], 1))
    except Exception as exc:
        job.update(status="error", error=str(exc))


def _resolve_upload(file_id):
    if not file_id or not re.fullmatch(r"[0-9a-f]{12}", file_id):
        raise ValueError("Fichier audio invalide")
    matches = list(UPLOADS.glob(file_id + ".*"))
    if not matches:
        raise ValueError("Fichier audio introuvable")
    return matches[0]


def mux_user_audio(video_path, audio_path, out_path, duration):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    fade_start = max(0.0, duration - 1.2)
    subprocess.run(
        [
            ffmpeg, "-y", "-loglevel", "error",
            "-i", str(video_path),
            "-stream_loop", "-1", "-i", str(audio_path),
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-af", f"afade=t=out:st={fade_start:.2f}:d=1.2",
            "-shortest", str(out_path),
        ],
        check=True,
        capture_output=True,
    )


def mux_audio(video_path, wav_path, out_path):
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run(
        [
            ffmpeg, "-y", "-loglevel", "error",
            "-i", str(video_path), "-i", str(wav_path),
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", str(out_path),
        ],
        check=True,
        capture_output=True,
    )


@app.post("/api/upload_music")
def upload_music():
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "Aucun fichier reçu"}), 400
    ext = file.filename.rsplit(".", 1)[-1].lower()
    if ext not in AUDIO_EXTENSIONS:
        return jsonify({"error": f"Format non supporté ({ext}). Formats acceptés : {', '.join(sorted(AUDIO_EXTENSIONS))}"}), 400
    blob = file.read()
    if len(blob) > MAX_AUDIO_SIZE:
        return jsonify({"error": "Fichier trop volumineux (30 Mo max)"}), 400
    if not blob:
        return jsonify({"error": "Fichier vide"}), 400
    audio_id = uuid.uuid4().hex[:12]
    (UPLOADS / f"{audio_id}.{ext}").write_bytes(blob)
    return jsonify({"id": audio_id, "name": file.filename})


@app.post("/api/generate")
def generate():
    params = request.get_json(force=True)
    video_id = uuid.uuid4().hex[:12]
    try:
        AnimationEngine(params)
    except (ValueError, TypeError) as exc:
        return jsonify({"error": str(exc)}), 400
    fmt = "gif" if params.get("format") == "gif" else "mp4"
    if params.get("music") == "perso":
        try:
            _resolve_upload(params.get("music_file", ""))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
    job = {
        "id": video_id,
        "status": "running",
        "done": 0,
        "total": max(1, int(float(params.get("duration", 8)) * int(params.get("fps", 30)))),
        "path": OUTPUTS / f"{video_id}.{fmt}",
        "start": time.time(),
    }
    with JOBS_LOCK:
        JOBS[video_id] = job
    threading.Thread(target=_run_job, args=(video_id, params), daemon=True).start()
    return jsonify({"job": video_id, "total": job["total"]})


@app.get("/api/progress/<job_id>")
def progress(job_id):
    job = JOBS.get(job_id)
    if not job:
        return jsonify({"error": "Tâche inconnue"}), 404
    ext = job["path"].suffix
    return jsonify({
        "id": job_id,
        "status": job["status"],
        "done": job["done"],
        "total": job["total"],
        "url": job.get("url"),
        "download": f"/outputs/{job_id}{ext}?download=1" if job["status"] == "done" else None,
        "seconds": job.get("seconds"),
        "error": job.get("error"),
    })


@app.get("/api/videos")
def videos():
    files = sorted(
        [p for p in OUTPUTS.iterdir() if p.suffix in (".mp4", ".gif")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return jsonify([
        {
            "id": p.stem,
            "url": f"/outputs/{p.name}",
            "size": p.stat().st_size,
            "created": time.strftime("%d/%m/%Y %H:%M", time.localtime(p.stat().st_mtime)),
        }
        for p in files[:30]
    ])


@app.get("/outputs/<name>")
def outputs(name):
    path = OUTPUTS / name
    if not path.exists() or Path(name).name != name:
        return jsonify({"error": "Vidéo introuvable"}), 404
    if request.args.get("download"):
        return send_from_directory(OUTPUTS, name, as_attachment=True)
    mimetype = "image/gif" if path.suffix == ".gif" else "video/mp4"
    return send_from_directory(OUTPUTS, name, mimetype=mimetype)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, threaded=True)
