#!/usr/bin/env python3
import sys, os, json, time, shutil, subprocess
from pathlib import Path

BASE_DIR_NAME = "protube-YouTube-downloader"
CONFIG_NAME   = "protube_config.json"
FOLDERS_TXT   = "protube-folders.txt"

OPTIONS = [
    {"num": 1, "label": "Single MP3",    "folder": "mp3-single-mp3-downloads", "ext": "mp3", "noplaylist": True,  "mode": "audio"},
    {"num": 2, "label": "Single MP4",    "folder": "mp4-single-mp4-downloads", "ext": "mp4", "noplaylist": True,  "mode": "video"},
    {"num": 3, "label": "Playlist MP3",  "folder": "playlist-mp3-downloads",   "ext": "mp3", "noplaylist": False, "mode": "audio"},
    {"num": 4, "label": "Playlist MP4",  "folder": "playlist-mp4-downloads",   "ext": "mp4", "noplaylist": False, "mode": "video"},
    {"num": 5, "label": "Auto-copy MP3", "folder": "auto-copy-mp3",            "ext": "mp3", "noplaylist": True,  "mode": "audio", "autocopy": True},
    {"num": 6, "label": "Auto-copy MP4", "folder": "auto-copy-mp4",            "ext": "mp4", "noplaylist": True,  "mode": "video", "autocopy": True},
]

def info(m): print(f"ℹ️  {m}")
def ok(m):   print(f"✅ {m}")
def warn(m): print(f"⚠️  {m}")
def err(m):  print(f"❌ {m}")
def run(cmd, check=True): return subprocess.run(cmd, check=check)
def which(x): return shutil.which(x) is not None

def read_os_release():
    d = {}
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                d[k.strip()] = v.strip().strip('"')
    except Exception:
        pass
    return d

def ensure_ffmpeg():
    if which("ffmpeg"):
        ok("ffmpeg is available.")
        return True
    warn("ffmpeg not found. Install it with your package manager.")
    return False

def _try_import(mod):
    try:
        __import__(mod)
        return True
    except Exception:
        return False

# ---------- Arch + Ubuntu/Kali ONLY ----------
def install_dependencies_system():
    osr = read_os_release()
    distro = (osr.get("ID") or "").lower()
    like   = (osr.get("ID_LIKE") or "").lower()

    is_arch = distro in ("arch", "manjaro", "endeavouros") or "arch" in like
    is_apt  = distro in ("ubuntu", "debian", "kali", "pop", "linuxmint") or any(x in like for x in ["debian","ubuntu"])

    if not (is_arch or is_apt):
        warn("Non-Arch / non-Ubuntu/Kali distro detected. Only Arch + Ubuntu/Kali are supported in this script.")
        return

    try:
        if is_arch:
            info("Using pacman (Arch)...")
            run(["sudo", "pacman", "-Syu", "--noconfirm"], check=True)
            run(["sudo", "pacman", "-S", "--needed", "yt-dlp", "ffmpeg", "xclip", "python-pyperclip"], check=True)
        else:
            info("Using apt (Ubuntu/Kali/Debian)...")
            run(["sudo", "apt", "update"], check=True)
            run(["sudo", "apt", "install", "-y", "yt-dlp", "ffmpeg", "xclip", "python3-pyperclip"], check=True)
        ok("System packages installed.")
    except subprocess.CalledProcessError:
        warn("System package install failed or some packages unavailable. Trying pipx fallback...")

    # Ensure clipboard tool
    if not (which("xclip") or which("xsel")):
        warn("xclip/xsel not found. Auto-copy mode needs one of them: "
             "Arch: pacman -S xclip | Ubuntu/Kali: apt install -y xclip")

    # Check core deps
    ytdlp_ok = which("yt-dlp") or _try_import("yt_dlp")
    pyclip_ok = _try_import("pyperclip")

    # Fallback: pipx (safe on Debian/Ubuntu/Kali; fine on Arch)
    if (not ytdlp_ok or not pyclip_ok):
        if not which("pipx"):
            try:
                if is_arch:
                    run(["sudo", "pacman", "-S", "--needed", "pipx"], check=True)
                else:
                    run(["sudo", "apt", "install", "-y", "pipx"], check=False)
                    if not which("pipx"):
                        run(["sudo", "apt", "install", "-y", "python3-pipx"], check=True)
            except subprocess.CalledProcessError:
                warn("Could not install pipx from system packages.")
        if which("pipx"):
            try:
                run(["pipx", "ensurepath"], check=False)
                if not which("yt-dlp"):
                    run(["pipx", "install", "yt-dlp"], check=False)
                if not _try_import("pyperclip"):
                    run(["pipx", "inject", "yt-dlp", "pyperclip"], check=False)
                ok("pipx fallback completed (yt-dlp/pyperclip).")
            except subprocess.CalledProcessError:
                warn("pipx fallback failed.")
        # Last resort on apt systems: allow pip to break system pkgs (user choice)
        if is_apt and (not (which("yt-dlp") or _try_import("yt_dlp")) or not _try_import("pyperclip")):
            warn("Using pip fallback with --break-system-packages (last resort).")
            try:
                run([sys.executable, "-m", "pip", "install", "--upgrade", "--break-system-packages", "yt-dlp", "pyperclip"], check=True)
                ok("Installed via pip fallback.")
            except subprocess.CalledProcessError:
                err("pip fallback failed. Install packages manually.")

    ensure_ffmpeg()

# ---------- Config & folders ----------
def load_config(base_dir: Path):
    p = base_dir / CONFIG_NAME
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            warn("Config exists but unreadable. Recreate it with option 2.")
    return None

def save_config(base_dir: Path, cfg: dict):
    (base_dir / CONFIG_NAME).write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    ok(f"Saved config: {base_dir / CONFIG_NAME}")

def create_dirs_and_manifest(base_dir: Path):
    base_dir.mkdir(exist_ok=True)
    for o in OPTIONS:
        d = base_dir / o["folder"]
        d.mkdir(parents=True, exist_ok=True)
        (d / ".gitkeep").touch(exist_ok=True)

    out_txt = base_dir / FOLDERS_TXT
    with out_txt.open("w", encoding="utf-8") as f:
        f.write("MenuNo | Label          | FileType | FolderName                  | FullPath\n")
        f.write("-------+----------------+----------+-----------------------------+---------------------------------------------\n")
        for o in OPTIONS:
            full_path = base_dir / o["folder"]
            f.write(f"{o['num']:>6} | {o['label']:<14} | {o['ext']:<8} | {o['folder']:<27} | {full_path}\n")
    ok(f"Created base folder: {base_dir}")
    ok(f"Wrote list: {out_txt}")

    cfg = {
        "base_dir": str(base_dir),
        "targets": {
            str(o["num"]): {
                "label": o["label"],
                "type": o["ext"],
                "noplaylist": o["noplaylist"],
                "mode": o["mode"],
                "autocopy": o.get("autocopy", False),
                "path": str(base_dir / o["folder"]),
            } for o in OPTIONS
        }
    }
    save_config(base_dir, cfg)
    return cfg

# ---------- yt-dlp ----------
def get_ydl():
    try:
        import yt_dlp
        return yt_dlp
    except ImportError:
        err("yt-dlp not installed. Run option 1.")
        return None

def download_with_ytdlp(target_dir: Path, url: str, mode: str, noplaylist: bool, filetype: str):
    yt_dlp = get_ydl()
    if yt_dlp is None:
        return
    ydl_opts = {
        "outtmpl": str(target_dir / "%(title)s [%(id)s].%(ext)s"),
        "noplaylist": noplaylist,
        "ignoreerrors": True,
        "quiet": False,
    }
    if mode == "audio":
        ydl_opts.update({
            "format": "bestaudio/best",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192"
            }],
        })
    else:
        ydl_opts.update({"format": "bv*+ba/b", "merge_output_format": "mp4"})
    try:
        ensure_ffmpeg()
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
        ok("Download finished.")
    except Exception as e:
        err(f"Download failed: {e}")

# ---------- ProTube download menu ----------
def is_youtube_url(s: str) -> bool:
    return any(x in s for x in ("youtube.com", "youtu.be"))

def protube_menu(cfg: dict):
    print("\n🎬 ProTube — Launch")
    print("===================")
    for o in OPTIONS:
        print(f"{o['num']}) {o['label']}")
    print("7) Return to previous page")
    print("8) Exit (kill process)")

    targets = cfg["targets"]
    while True:
        try:
            choice = input("Select [1-8]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return
        if choice == "7": return
        if choice == "8": sys.exit(0)
        if choice not in targets:
            warn("Invalid option.")
            continue

        t = targets[choice]
        target_dir = Path(t["path"])
        target_dir.mkdir(parents=True, exist_ok=True)

        if t.get("autocopy"):
            try:
                import pyperclip
            except ImportError:
                err("pyperclip not installed. Use menu option 1.")
                continue
            if not (which("xclip") or which("xsel")):
                warn("Clipboard tool missing (xclip/xsel). Auto-copy may not work.")
            print("\n📋 Watching clipboard for YouTube links... (Ctrl+C to stop)\n")
            last = ""
            try:
                while True:
                    try:
                        clip = pyperclip.paste().strip()
                    except Exception:
                        clip = ""
                    if clip and clip != last and is_youtube_url(clip):
                        print(f"🔗 {clip}")
                        download_with_ytdlp(target_dir, clip, t["mode"], t["noplaylist"], t["type"])
                        last = clip
                    time.sleep(1.0)
            except KeyboardInterrupt:
                print("\n⏹️  Auto-copy stopped.")
                continue
        else:
            url = input("Paste YouTube URL: ").strip()
            if not url:
                warn("Empty URL.")
                continue
            download_with_ytdlp(target_dir, url, t["mode"], t["noplaylist"], t["type"])

# ---------- Setup menu (always reprint after actions) ----------
def print_setup_menu():
    print("\nProTube — Setup")
    print("===============")
    print("1) Install dependencies (Arch pacman / Ubuntu-Kali apt)")
    print("2) Create folders and set them, then launch")
    print("3) Launch (use existing config)")
    print("4) Exit")

def menu_top():
    base_dir = Path.cwd() / BASE_DIR_NAME
    print_setup_menu()

    while True:
        try:
            sel = input("Select [1-4]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            return

        if sel == "1":
            install_dependencies_system()
            print_setup_menu()

        elif sel == "2":
            cfg = create_dirs_and_manifest(base_dir)
            protube_menu(cfg)
            print_setup_menu()

        elif sel == "3":
            cfg = load_config(base_dir)
            if not cfg:
                warn("No config found. Use option 2 first.")
                print_setup_menu()
                continue
            protube_menu(cfg)
            print_setup_menu()

        elif sel == "4":
            print("Bye.")
            return

        else:
            warn("Invalid option.")
            print_setup_menu()

if __name__ == "__main__":
    menu_top()
