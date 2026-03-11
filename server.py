"""
NovaFetch API Server — Production (Render.com)
Run locally:  python server.py
Render auto-runs via: gunicorn server:app
"""

import os, re, tempfile, shutil
from flask import Flask, jsonify, request, Response, abort
from flask_cors import CORS
import yt_dlp

app = Flask(__name__)
CORS(app)  # Allow requests from any origin (your HTML frontend)

PORT = int(os.environ.get("PORT", 5000))

SUPPORTED = re.compile(
    r"(youtube\.com|youtu\.be|tiktok\.com|"
    r"facebook\.com|fb\.watch|instagram\.com|"
    r"twitter\.com|x\.com)", re.I
)

# ─────────────────────────────────────
# Helpers
# ─────────────────────────────────────
def is_audio(fmt):
    return (
        fmt.get("vcodec") in ("none", None, "")
        and fmt.get("acodec") not in ("none", None, "")
    ) or fmt.get("ext") in ("mp3", "m4a", "ogg", "opus", "flac")

def fmt_size(b):
    if not b: return ""
    mb = b / 1_048_576
    return f"{mb:.1f} MB" if mb >= 1 else f"{b/1024:.0f} KB"

def human_quality(f):
    if f.get("height"): return f"{f['height']}p"
    if f.get("abr"):    return f"{int(f['abr'])}k audio"
    return f.get("format_note") or f.get("format_id") or "?"

QUALITY_RANK = {
    "2160p":1,"4k":1,"1440p":2,"1080p":3,
    "720p":4,"480p":5,"360p":6,"240p":7,"144p":8
}
def q_score(label):
    l = label.lower()
    for k, v in QUALITY_RANK.items():
        if k in l: return v
    return 50

def sanitize(s):
    return re.sub(r'[^\w\s\-\.]', '_', s or 'media').strip()[:80]

# ─────────────────────────────────────
# GET /  — health check
# ─────────────────────────────────────
@app.route("/")
def index():
    return jsonify({"status": "NovaFetch API running", "version": "2.1.0"})

# ─────────────────────────────────────
# GET /info?url=URL
# ─────────────────────────────────────
@app.route("/info")
def info():
    url = request.args.get("url", "").strip()
    if not url or not SUPPORTED.search(url):
        return jsonify({"error": "unsupported", "detail": "URL not supported"}), 400

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info_dict = ydl.extract_info(url, download=False)
    except yt_dlp.utils.DownloadError as e:
        msg = str(e).lower()
        if "private" in msg or "unavailable" in msg or "removed" in msg:
            return jsonify({"error": "media_private"}), 403
        return jsonify({"error": "fetch_failed", "detail": str(e)}), 502
    except Exception as e:
        return jsonify({"error": "server_error", "detail": str(e)}), 500

    title     = info_dict.get("title") or "Untitled"
    thumbnail = info_dict.get("thumbnail") or ""
    duration  = info_dict.get("duration") or 0
    uploader  = info_dict.get("uploader") or info_dict.get("channel") or ""

    raw_formats = info_dict.get("formats") or []
    video_fmts, audio_fmts = [], []

    for f in raw_formats:
        fmt_url = f.get("url") or f.get("manifest_url") or ""
        if not fmt_url: continue
        ext     = (f.get("ext") or "mp4").lower()
        quality = human_quality(f)
        size    = fmt_size(f.get("filesize") or f.get("filesize_approx"))
        fmt_id  = f.get("format_id", "")

        item = {
            "format_id": fmt_id,
            "quality":   quality,
            "ext":       ext,
            "size":      size,
            "url":       fmt_url,
        }
        if is_audio(f):
            item["audio"] = True
            audio_fmts.append(item)
        else:
            item["audio"]     = False
            item["has_audio"] = f.get("acodec") not in ("none", None, "")
            video_fmts.append(item)

    # Sort + deduplicate video
    video_fmts.sort(key=lambda x: q_score(x["quality"]))
    seen, deduped = set(), []
    for v in video_fmts:
        k = (v["quality"], v["ext"])
        if k not in seen:
            seen.add(k); deduped.append(v)
    video_fmts = deduped[:8]

    # Label top entries
    for i, v in enumerate(video_fmts):
        v["label"] = ["Best Quality","High Quality","Standard Quality"][i] if i < 3 else v["quality"]

    audio_fmts = audio_fmts[-3:]
    all_fmts   = video_fmts + audio_fmts

    # Best playable URL (mp4 with audio)
    play_url = next(
        (v["url"] for v in video_fmts if v.get("has_audio") and v["ext"] in ("mp4","webm")),
        ""
    )

    return jsonify({
        "title":     title,
        "thumbnail": thumbnail,
        "duration":  duration,
        "uploader":  uploader,
        "formats":   all_fmts,
        "play_url":  play_url,
        "is_video":  len(video_fmts) > 0,
    })

# ─────────────────────────────────────
# GET /download?url=URL&fmt=FORMAT_ID
# ─────────────────────────────────────
@app.route("/download")
def download():
    url    = request.args.get("url", "").strip()
    fmt_id = request.args.get("fmt", "bestvideo+bestaudio/best").strip()
    if not url: abort(400, "Missing url")

    tmp_dir = tempfile.mkdtemp(prefix="nf_dl_")
    try:
        ydl_opts = {
            "quiet":       True,
            "no_warnings": True,
            "noplaylist":  True,
            "format":      fmt_id,
            "outtmpl":     os.path.join(tmp_dir, "%(title)s.%(ext)s"),
            "merge_output_format": "mp4",
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info_dict = ydl.extract_info(url, download=True)

        # Find downloaded file
        filename = None
        for f in os.listdir(tmp_dir):
            filename = os.path.join(tmp_dir, f); break
        if not filename: abort(500, "File not found")

        ext       = filename.rsplit(".", 1)[-1]
        safe_name = sanitize(info_dict.get("title", "video"))
        file_size = os.path.getsize(filename)

        def generate():
            try:
                with open(filename, "rb") as fh:
                    while True:
                        chunk = fh.read(512 * 1024)
                        if not chunk: break
                        yield chunk
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

        headers = {
            "Content-Disposition": f'attachment; filename="{safe_name}.{ext}"',
            "Content-Type":        "video/mp4" if ext == "mp4" else "application/octet-stream",
            "Content-Length":      str(file_size),
        }
        return Response(generate(), headers=headers, direct_passthrough=True)

    except Exception as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        abort(502, str(e))

# ─────────────────────────────────────
# GET /audio?url=URL
# ─────────────────────────────────────
@app.route("/audio")
def audio():
    url = request.args.get("url", "").strip()
    if not url: abort(400, "Missing url")

    tmp_dir = tempfile.mkdtemp(prefix="nf_audio_")
    try:
        ydl_opts = {
            "quiet":       True,
            "no_warnings": True,
            "noplaylist":  True,
            "format":      "bestaudio/best",
            "outtmpl":     os.path.join(tmp_dir, "%(title)s.%(ext)s"),
            "postprocessors": [{
                "key":              "FFmpegExtractAudio",
                "preferredcodec":   "mp3",
                "preferredquality": "192",
            }],
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info_dict = ydl.extract_info(url, download=True)

        filename = None
        for f in os.listdir(tmp_dir):
            filename = os.path.join(tmp_dir, f); break
        if not filename: abort(500, "Audio file not found")

        ext       = filename.rsplit(".", 1)[-1]
        safe_name = sanitize(info_dict.get("title", "audio"))
        file_size = os.path.getsize(filename)

        def generate():
            try:
                with open(filename, "rb") as fh:
                    while True:
                        chunk = fh.read(512 * 1024)
                        if not chunk: break
                        yield chunk
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

        headers = {
            "Content-Disposition": f'attachment; filename="{safe_name}.{ext}"',
            "Content-Type":        "audio/mpeg" if ext == "mp3" else "audio/mp4",
            "Content-Length":      str(file_size),
        }
        return Response(generate(), headers=headers, direct_passthrough=True)

    except Exception as e:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        abort(502, str(e))

if __name__ == "__main__":
    print(f"\n  NovaFetch API → http://localhost:{PORT}\n")
    app.run(host="0.0.0.0", port=PORT, debug=False, threaded=True)
