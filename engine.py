import json
import os
import subprocess
import sys
import urllib.request

NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

APP_DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", "."), "YTMusicDownloader")
YTDLP_EXE = os.path.join(APP_DATA_DIR, "yt-dlp.exe")
YTDLP_RELEASE_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"


def get_ffmpeg_dir():
    """Cari folder yang berisi ffmpeg.exe baik saat run script maupun setelah jadi .exe."""
    candidates = []
    if getattr(sys, "frozen", False):
        if hasattr(sys, "_MEIPASS"):
            candidates.append(os.path.join(sys._MEIPASS, "bin"))
            candidates.append(sys._MEIPASS)
        exe_dir = os.path.dirname(sys.executable)
        candidates.append(os.path.join(exe_dir, "bin"))
        candidates.append(exe_dir)
    else:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        candidates.append(os.path.join(script_dir, "bin"))
        candidates.append(script_dir)

    for folder in candidates:
        if os.path.exists(os.path.join(folder, "ffmpeg.exe")):
            return folder
    return None  # Fallback ke System PATH


def ensure_ytdlp():
    """Unduh yt-dlp.exe otomatis ke LocalAppData jika belum ada."""
    os.makedirs(APP_DATA_DIR, exist_ok=True)
    if os.path.exists(YTDLP_EXE):
        return True

    tmp_path = YTDLP_EXE + ".tmp"
    req = urllib.request.Request(
        YTDLP_RELEASE_URL,
        headers={"User-Agent": "YTMusicDownloader/1.0"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp, open(tmp_path, "wb") as out:
        while True:
            chunk = resp.read(65536)
            if not chunk:
                break
            out.write(chunk)
    os.replace(tmp_path, YTDLP_EXE)
    return True


def get_ytdlp_version():
    if not os.path.exists(YTDLP_EXE):
        return None
    res = subprocess.run(
        [YTDLP_EXE, "--version"],
        capture_output=True,
        text=True,
        creationflags=NO_WINDOW,
        timeout=15,
    )
    return res.stdout.strip() if res.returncode == 0 else None


def update_ytdlp():
    """Jalankan self-update bawaan yt-dlp.exe tanpa perlu rebuild aplikasi."""
    ensure_ytdlp()
    res = subprocess.run(
        [YTDLP_EXE, "-U"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=NO_WINDOW,
        timeout=120,
    )
    output = (res.stdout or res.stderr).strip()
    return res.returncode == 0, output


def fetch_video_info(url):
    """Validasi link dan ambil judul serta durasi dalam format JSON."""
    cmd = [
        YTDLP_EXE,
        "--dump-json",
        "--no-playlist",
        "--no-warnings",
        "--extractor-args", "youtube:player_client=android",
        url,
    ]
    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=NO_WINDOW,
        timeout=25,
    )
    if res.returncode != 0 or not res.stdout.strip():
        return None

    first_line = res.stdout.strip().splitlines()[0]
    data = json.loads(first_line)
    title = data.get("title")
    if not title:
        return None

    return {
        "url": url,
        "title": title,
        "duration": data.get("duration"),
    }


def download_audio(
    url,
    target_folder,
    audio_format="mp3",
    audio_quality="192",
    on_progress=None,
    on_converting=None,
):
    """Unduh dan konversi audio sembari melaporkan progress secara real-time."""
    ffmpeg_dir = get_ffmpeg_dir()
    cmd = [
        YTDLP_EXE,
        "-f", "bestaudio/best",
        "--no-playlist",
        "--windows-filenames",
        "--extractor-args", "youtube:player_client=android",
        "-x",
        "--audio-format", audio_format,
        "--audio-quality", f"{audio_quality}K",
        "--retries", "10",
        "--fragment-retries", "10",
        "--newline",
        "--progress-template",
        "download:PROGRESS|%(progress._percent_str)s|%(progress._speed_str)s",
        "-o", os.path.join(target_folder, "%(title)s.%(ext)s"),
    ]

    if ffmpeg_dir:
        cmd.extend(["--ffmpeg-location", ffmpeg_dir])

    cmd.append(url)

    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=NO_WINDOW,
    )

    last_error = ""
    for raw_line in process.stdout:
        line = raw_line.strip()
        if line.startswith("PROGRESS|") and on_progress:
            parts = line.split("|", 2)
            if len(parts) == 3:
                pct_str = parts[1].strip()
                speed_str = parts[2].strip()
                try:
                    ratio = float(pct_str.replace("%", "").strip()) / 100.0
                    on_progress(max(0.0, min(1.0, ratio)), pct_str, speed_str)
                except ValueError:
                    pass
        elif "[ExtractAudio]" in line and on_converting:
            on_converting()
        elif "ERROR:" in line:
            last_error = line

    process.wait()
    return process.returncode == 0, last_error