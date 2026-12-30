import base64
import os
import re
import subprocess
import threading
import time
from urllib.parse import urlparse

from flask import Flask, render_template, request, jsonify, send_file, abort

import yt_dlp

app = Flask(__name__)

VERSION = "2.1.9"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_BIN = os.path.join(BASE_DIR, ".bin")
if os.path.isdir(LOCAL_BIN) and LOCAL_BIN not in os.environ.get("PATH", ""):
    os.environ["PATH"] = LOCAL_BIN + os.pathsep + os.environ.get("PATH", "")

DEFAULT_DIR = "/tmp/yt-dlp-downloads" if os.environ.get("RENDER") else os.path.join(BASE_DIR, "downloads")
DOWNLOAD_DIR = os.environ.get("DOWNLOAD_DIR", DEFAULT_DIR)
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

COOKIE_FILE = os.path.join(DOWNLOAD_DIR, "cookies.txt")


def get_cookies_file():
    """Return path to cookies file if YOUTUBE_COOKIES or YOUTUBE_COOKIES_B64 env var is set."""
    raw = os.environ.get("YOUTUBE_COOKIES", "").strip()
    if not raw:
        b64 = os.environ.get("YOUTUBE_COOKIES_B64", "").strip()
        if b64:
            try:
                raw = base64.b64decode(b64).decode("utf-8", errors="replace")
            except Exception:
                raw = ""
    if not raw:
        return None
    if not raw.startswith("# Netscape HTTP Cookie File"):
        raw = "# Netscape HTTP Cookie File\n" + raw
    with open(COOKIE_FILE, "w", newline="\n") as f:
        f.write(raw.rstrip("\n") + "\n")
    return COOKIE_FILE


# Production limits (boleh ubah melalui environment variable)
MAX_DURATION_SECONDS = int(os.environ.get("MAX_DURATION_SECONDS", 3600))
FILE_TTL_SECONDS = int(os.environ.get("FILE_TTL_SECONDS", 3600))
DOWNLOAD_LIMIT_PER_HOUR = int(os.environ.get("DOWNLOAD_LIMIT_PER_HOUR", 10))
INFO_LIMIT_PER_HOUR = int(os.environ.get("INFO_LIMIT_PER_HOUR", 60))
MAX_CONCURRENT_DOWNLOADS = int(os.environ.get("MAX_CONCURRENT_DOWNLOADS", 2))

ALLOWED_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be",
}

JOBS = {}
JOBS_LOCK = threading.Lock()
RATE_LIMITS = {}
RATE_LOCK = threading.Lock()
DOWNLOAD_SEM = threading.BoundedSemaphore(MAX_CONCURRENT_DOWNLOADS)


def is_valid_youtube_url(url):
    try:
        parsed = urlparse(url)
    except Exception:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    return host in ALLOWED_HOSTS


def check_rate_limit(key, limit, window=3600):
    now = time.time()
    with RATE_LOCK:
        arr = RATE_LIMITS.setdefault(key, [])
        arr[:] = [t for t in arr if now - t < window]
        if len(arr) >= limit:
            return False
        arr.append(now)
        return True


def client_ip():
    fwd = request.headers.get("X-Forwarded-For")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.remote_addr or "unknown"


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
            if job_id in JOBS:
                JOBS[job_id]["progress"] = text
    elif d["status"] == "finished":
        with JOBS_LOCK:
            if job_id in JOBS:
                JOBS[job_id]["progress"] = "Muat turun selesai, sedang memotong video..."
                JOBS[job_id]["status"] = "processing"


def cleanup_old_files():
    now = time.time()
    try:
        for entry in os.listdir(DOWNLOAD_DIR):
            path = os.path.join(DOWNLOAD_DIR, entry)
            try:
                if os.path.isfile(path) and now - os.path.getmtime(path) > FILE_TTL_SECONDS:
                    os.remove(path)
            except OSError:
                pass
    except OSError:
        pass
    with JOBS_LOCK:
        stale = [jid for jid, j in JOBS.items() if now - j.get("created", now) > FILE_TTL_SECONDS]
        for jid in stale:
            JOBS.pop(jid, None)


def cleanup_loop():
    while True:
        time.sleep(300)
        cleanup_old_files()


threading.Thread(target=cleanup_loop, daemon=True).start()


@app.route("/")
def index():
    return render_template("index.html", version=VERSION)


@app.route("/health")
def health():
    return jsonify({"ok": True, "version": VERSION})


@app.route("/debug/cookies")
def debug_cookies():
    raw_set = bool(os.environ.get("YOUTUBE_COOKIES"))
    b64_set = bool(os.environ.get("YOUTUBE_COOKIES_B64"))
    cf = get_cookies_file()
    file_exists = os.path.isfile(COOKIE_FILE) if cf else False
    # Check node availability
    import shutil
    node_path = shutil.which("node")
    file_size = os.path.getsize(COOKIE_FILE) if file_exists else 0
    # Read first 3 lines of cookie file
    cookie_preview = ""
    if file_exists:
        try:
            with open(COOKIE_FILE) as f:
                lines = f.readlines()
                cookie_preview = "".join(lines[:3]).strip()
        except Exception:
            cookie_preview = "error reading"
    return jsonify({
        "raw_env_set": raw_set,
        "b64_env_set": b64_set,
        "cookie_file_exists": file_exists,
        "cookie_file_path": cf,
        "node_path": node_path,
        "cookie_file_size": file_size,
        "cookie_preview": cookie_preview,
        "version": VERSION,
    })


@app.route("/api/info", methods=["POST"])
def api_info():
    data = request.get_json(force=True) or {}
    url = (data.get("url") or "").strip()
    if not url:
        return jsonify({"error": "Sila masukkan URL YouTube"}), 400
    if not is_valid_youtube_url(url):
        return jsonify({"error": "Hanya URL YouTube dibenarkan"}), 400
    if not check_rate_limit("info:" + client_ip(), INFO_LIMIT_PER_HOUR):
        return jsonify({"error": "Terlalu banyak permintaan. Sila cuba sebentar lagi."}), 429

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "cookiefile": get_cookies_file(),
        "js_runtimes": {"node": {}},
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
    if not is_valid_youtube_url(url):
        return jsonify({"error": "Hanya URL YouTube dibenarkan"}), 400
    if not check_rate_limit("download:" + client_ip(), DOWNLOAD_LIMIT_PER_HOUR):
        return jsonify({"error": "Had muat turun mencapai. Sila cuba sebentar lagi."}), 429
    if not DOWNLOAD_SEM.acquire(blocking=False):
        return jsonify({"error": "Server sibuk. Sila cuba sebentar lagi."}), 503

    job_id = os.urandom(8).hex()
    out_tmpl = os.path.join(DOWNLOAD_DIR, "%(id)s.%(ext)s")

    ydl_opts = {
        "format": format_id,
        "outtmpl": out_tmpl,
        "merge_output_format": "mp4",
        "progress_hooks": [lambda d: job_progress(job_id, d)],
        "quiet": True,
        "no_warnings": True,
        "cookiefile": get_cookies_file(),
        "js_runtimes": {"node": {}},
    }

    with JOBS_LOCK:
        JOBS[job_id] = {"status": "starting", "progress": "Mula muat turun...", "filename": None, "error": None, "created": time.time()}

    def run():
        try:
            with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "skip_download": True,
                                   "cookiefile": get_cookies_file(),
                                   "js_runtimes": {"node": {}}}) as ydl_meta:
                meta = ydl_meta.extract_info(url, download=False)
            duration = meta.get("duration") or 0
            if MAX_DURATION_SECONDS and duration > MAX_DURATION_SECONDS:
                with JOBS_LOCK:
                    JOBS[job_id]["status"] = "error"
                    JOBS[job_id]["error"] = f"Video terlalu panjang (max {MAX_DURATION_SECONDS // 60} minit)"
                    JOBS[job_id]["progress"] = JOBS[job_id]["error"]
                return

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
                    try:
                        os.remove(downloaded_file)
                    except OSError:
                        pass
                    final_file = cut_file
                else:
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
        finally:
            DOWNLOAD_SEM.release()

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
    if ".." in filename or filename.startswith("/"):
        abort(400)
    path = os.path.join(DOWNLOAD_DIR, filename)
    if not os.path.isfile(path):
        base = filename.rsplit(".", 1)[0] if "." in filename else filename
        for entry in os.listdir(DOWNLOAD_DIR):
            if entry.startswith(base + "."):
                path = os.path.join(DOWNLOAD_DIR, entry)
                break
        else:
            abort(404)
    return send_file(path, as_attachment=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    try:
        from waitress import serve
        serve(app, host="0.0.0.0", port=port)
    except ImportError:
        app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
