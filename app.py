import os
import re
import subprocess
import threading
from flask import Flask, render_template, request, jsonify, send_file, abort

import yt_dlp

app = Flask(__name__)

VERSION = "1.14.0"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DOWNLOAD_DIR = os.path.join(BASE_DIR, "downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

JOBS = {}
JOBS_LOCK = threading.Lock()


def to_seconds(value):
    """Tukar masa HH:MM:SS atau MM:SS kepada saat. Terima string atau nombor."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    value = str(value).strip()
    if value == "":
        return None
    parts = value.split(":")
    parts = [int(p) for p in parts if p.isdigit()]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    if len(parts) == 1:
        return float(parts[0])
    return None


def sanitize_filename(name):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', name)[:120] or "video"


def job_progress(job_id, d):
    if d["status"] == "downloading":
        percent = d.get("_percent_str", "0.0%").strip()
        speed = d.get("_speed_str", "")
        eta = d.get("_eta", "")
        text = f"{percent} {speed} ETA {eta}s".strip()
        with JOBS_LOCK:
            JOBS[job_id]["progress"] = text
    elif d["status"] == "finished":
        with JOBS_LOCK:
            JOBS[job_id]["progress"] = "Muat turun selesai, sedang memotong video..."
            JOBS[job_id]["status"] = "processing"


@app.route("/")
def index():
    return render_template("index.html", version=VERSION)


@app.route("/api/info", methods=["POST"])
def api_info():
    data = request.get_json(force=True) or {}
    url = (data.get("url") or "").strip()
    if not url:
        return jsonify({"error": "Sila masukkan URL YouTube"}), 400

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        return jsonify({"error": f"Gagal ambil maklumat video: {e}"}), 400

    formats = []
    for f in info.get("formats", []):
        if not f.get("url"):
            continue
        fmt = {
            "format_id": f.get("format_id"),
            "ext": f.get("ext"),
            "resolution": f.get("resolution") or "audio",
            "acodec": f.get("acodec"),
            "vcodec": f.get("vcodec"),
            "filesize": f.get("filesize") or f.get("filesize_approx"),
            "fps": f.get("fps"),
        }
        formats.append(fmt)

    return jsonify({
        "title": info.get("title"),
        "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"),
        "uploader": info.get("uploader"),
        "formats": formats,
    })


@app.route("/api/download", methods=["POST"])
def api_download():
    data = request.get_json(force=True) or {}
    url = (data.get("url") or "").strip()
    format_id = data.get("format_id", "best")
    start_sec = to_seconds(data.get("start_time"))
    end_sec = to_seconds(data.get("end_time"))
    if not url:
        return jsonify({"error": "Sila masukkan URL YouTube"}), 400

    job_id = os.urandom(8).hex()
    out_tmpl = os.path.join(DOWNLOAD_DIR, "%(id)s.%(ext)s")

    sections = None
    if start_sec is not None and end_sec is not None and end_sec > start_sec:
        sections = f"*{start_sec}-{end_sec}"

    ydl_opts = {
        "format": format_id,
        "outtmpl": out_tmpl,
        "merge_output_format": "mp4",
        "progress_hooks": [lambda d: job_progress(job_id, d)],
        "quiet": True,
        "no_warnings": True,
    }

    with JOBS_LOCK:
        JOBS[job_id] = {"status": "starting", "progress": "Mula muat turun...", "filename": None, "error": None}

    def run():
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                video_id = info.get("id")
                downloaded_file = None
                if video_id:
                    for entry in os.listdir(DOWNLOAD_DIR):
                        if entry.startswith(video_id + "."):
                            downloaded_file = os.path.join(DOWNLOAD_DIR, entry)
                            break
                if not downloaded_file:
                    guessed = ydl.prepare_filename(info)
                    if os.path.isfile(guessed):
                        downloaded_file = guessed

            final_file = downloaded_file

            # Cut section with ffmpeg if start and end times are given
            if start_sec is not None and end_sec is not None and end_sec > start_sec and downloaded_file:
                base, ext = os.path.splitext(downloaded_file)
                cut_file = base + "_cut" + ext
                ffmpeg_cmd = [
                    "ffmpeg", "-y",
                    "-i", downloaded_file,
                    "-ss", str(start_sec),
                    "-to", str(end_sec),
                    "-c", "copy",
                    cut_file
                ]
                result = subprocess.run(ffmpeg_cmd, capture_output=True, text=True)
                if result.returncode == 0 and os.path.isfile(cut_file):
                    # Replace original with cut version
                    try:
                        os.remove(downloaded_file)
                    except OSError:
                        pass
                    final_file = cut_file
                else:
                    # ffmpeg cut failed, keep original full download
                    with JOBS_LOCK:
                        JOBS[job_id]["progress"] = "Potong video gagal, menyimpan video penuh"

            filename = os.path.basename(final_file) if final_file else None

            with JOBS_LOCK:
                if filename:
                    JOBS[job_id]["status"] = "done"
                    JOBS[job_id]["filename"] = filename
                    JOBS[job_id]["progress"] = "Sedia untuk muat turun"
                else:
                    JOBS[job_id]["status"] = "error"
                    JOBS[job_id]["error"] = "Fail muatan turun tidak jumpa di fail sistem"
                    JOBS[job_id]["progress"] = "Rojak: fail tidak jumpa"
        except Exception as e:
            with JOBS_LOCK:
                JOBS[job_id]["status"] = "error"
                JOBS[job_id]["error"] = str(e)
                JOBS[job_id]["progress"] = "Rojak: " + str(e)

    threading.Thread(target=run, daemon=True).start()
    return jsonify({"job_id": job_id})


@app.route("/api/status/<job_id>")
def api_status(job_id):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job:
        abort(404)
    return jsonify(job)


@app.route("/api/file/<path:filename>")
def api_file(filename):
    # Prevent path traversal
    if ".." in filename or filename.startswith("/"):
        abort(400)
    path = os.path.join(DOWNLOAD_DIR, filename)
    if not os.path.isfile(path):
        # Fallback: try to find any file matching the base name prefix
        base = filename.rsplit(".", 1)[0] if "." in filename else filename
        for entry in os.listdir(DOWNLOAD_DIR):
            if entry.startswith(base + "."):
                path = os.path.join(DOWNLOAD_DIR, entry)
                break
        else:
            abort(404)
    return send_file(path, as_attachment=True)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True, use_reloader=False)
