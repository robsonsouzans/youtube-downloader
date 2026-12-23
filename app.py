"""Ressoa - baixe playlists, canais e vídeos do YouTube em MP3 ou MP4.

Autor: Robson Souza

Dois modos:
- local (python app.py): o servidor grava direto na pasta Downloads do computador.
- nuvem (Vercel): cada arquivo é baixado no servidor e enviado ao navegador,
  que salva na pasta Downloads de quem está usando.
"""
import glob
import os
import re
import shutil
import tempfile
import threading
import time
import unicodedata
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, urlparse

from flask import Flask, Response, jsonify, request, send_from_directory
import yt_dlp

APP_NAME = "Ressoa"
AUTHOR = "Robson Souza"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CLOUD = bool(os.environ.get("VERCEL")) or os.environ.get("RESSOA_MODE") == "cloud"
DOWNLOADS = os.path.join(os.path.expanduser("~"), "Downloads")
# Mantém a pasta da versão anterior (YT Downloader), se existir, para não baixar tudo de novo
DEFAULT_OUT = next((p for p in (os.path.join(DOWNLOADS, "YT Downloader"),) if os.path.isdir(p)),
                   os.path.join(DOWNLOADS, APP_NAME))
# Poucos simultâneos + pausas evitam o bloqueio "confirme que você não é um robô" do YouTube
DEFAULT_PARALLEL = 2 if CLOUD else 3
MAX_PARALLEL = 4 if CLOUD else 8
BLOCK_BACKOFF = [5 * 60, 10 * 60, 20 * 60, 30 * 60]  # espera após cada bloqueio seguido
BROWSERS = ("firefox", "edge", "chrome", "brave", "opera")
ALLOWED_HOSTS = ("youtube.com", "youtu.be", "youtube-nocookie.com")

app = Flask(__name__, static_folder=os.path.join(BASE_DIR, "static"))
jobs = {}
jobs_lock = threading.Lock()


# ---------- ferramentas externas (ffmpeg e runtime JS exigido pelo YouTube) ----------

def find_ffmpeg():
    if os.environ.get("RESSOA_FFMPEG") != "bundled":
        if shutil.which("ffmpeg") and shutil.which("ffprobe"):
            return None  # já está no PATH
        pattern = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet",
                               "Packages", "*FFmpeg*", "*", "bin", "ffmpeg.exe")
        hits = glob.glob(pattern)
        if hits:
            return os.path.dirname(hits[0])
    try:  # binário que vem no pacote imageio-ffmpeg (usado no Vercel)
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def find_js_runtimes():
    runtimes = {}
    if shutil.which("node"):
        runtimes["node"] = {}
    try:  # binário do pacote "deno" (usado no Vercel, onde não há Node no runtime Python)
        import deno
        runtimes["deno"] = {"path": deno.find_deno_bin()}
    except Exception:
        pass
    return runtimes


FFMPEG = find_ffmpeg()
JS_RUNTIMES = find_js_runtimes()
# O FFmpeg embutido não traz o ffprobe; sem ele a capa não é embutida (o resto funciona)
HAS_FFPROBE = bool(FFMPEG is None and shutil.which("ffprobe")) or bool(
    FFMPEG and os.path.isdir(FFMPEG) and glob.glob(os.path.join(FFMPEG, "ffprobe*")))


LOCAL_COOKIES = os.path.join(BASE_DIR, "cookies.txt")
COOKIE_TMP = os.path.join(tempfile.gettempdir(), "ressoa-cookies")


def youtube_cookies(text):
    """Mantém só as linhas de cookies do YouTube de um arquivo Netscape (descarta outros sites)."""
    lines = []
    for line in text.splitlines():
        domain = line.split("\t", 1)[0].removeprefix("#HttpOnly_").lstrip(".")
        if line.count("\t") >= 6 and (domain == "youtube.com" or domain.endswith(".youtube.com")):
            lines.append(line)
    return lines


def cookie_source():
    """Cookies do YouTube: variável YT_COOKIES (Vercel) ou arquivo cookies.txt ao lado do app.py."""
    if os.environ.get("YT_COOKIES"):
        return "YT_COOKIES", youtube_cookies(os.environ["YT_COOKIES"])
    if os.path.isfile(LOCAL_COOKIES):
        with open(LOCAL_COOKIES, encoding="utf-8", errors="ignore") as f:
            return "cookies.txt", youtube_cookies(f.read())
    return None, []


def cookie_file():
    """Cópia temporária, por download, só com os cookies do YouTube. Uma cópia por vez porque
    o yt-dlp regrava o arquivo ao terminar, e downloads em paralelo não podem disputar o mesmo."""
    _, lines = cookie_source()
    if not lines:
        return None
    os.makedirs(COOKIE_TMP, exist_ok=True)
    for old in glob.glob(os.path.join(COOKIE_TMP, "*.txt")):  # limpa cópias antigas
        try:
            if time.time() - os.path.getmtime(old) > 3600:
                os.remove(old)
        except OSError:
            pass
    path = os.path.join(COOKIE_TMP, uuid.uuid4().hex + ".txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Netscape HTTP Cookie File\n" + "\n".join(lines) + "\n")
    return path


def base_opts():
    opts = {"quiet": True, "no_warnings": True, "js_runtimes": JS_RUNTIMES, "cachedir": os.path.join(tempfile.gettempdir(), "ressoa-cache")}
    if FFMPEG:
        opts["ffmpeg_location"] = FFMPEG
    cookies = cookie_file()
    if cookies:
        opts["cookiefile"] = cookies
    if os.environ.get("YT_PROXY"):
        opts["proxy"] = os.environ["YT_PROXY"]
    return opts


# ---------- utilidades ----------

def safe_name(name):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name or "Sem titulo").strip(" .")[:150] or "Sem titulo"


def title_key(title):
    """Chave para comparar títulos: ignora maiúsculas, acentos, pontuação e os
    caracteres que o Windows troca no nome do arquivo (ex.: | vira ｜)."""
    t = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", title or ""))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", t.lower())


def existing_titles(out_dir, ext):
    """Títulos (normalizados) de todos os arquivos .ext já salvos em qualquer subpasta."""
    keys = set()
    for root, _, files in os.walk(out_dir):
        for f in files:
            stem, e = os.path.splitext(f)
            if e.lower() == "." + ext:
                keys.add(title_key(stem))
    return keys


def archived_ids(out_dir, fmt):
    """IDs já baixados, lidos do registro que o yt-dlp mantém na pasta de destino."""
    try:
        with open(os.path.join(out_dir, f".baixados_{fmt}.txt"), encoding="utf-8") as f:
            return {line.split()[-1] for line in f if line.strip()}
    except FileNotFoundError:
        return set()


def is_youtube(url):
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS)


CHANNEL_RE = re.compile(r"^(?:https?://)?(?:www\.|m\.)?youtube\.com/(@[^/?#]+|channel/[^/?#]+|c/[^/?#]+|user/[^/?#]+)"
                        r"(?:/(featured|home))?/?(?:[?#].*)?$")


def expand_url(url):
    """Reconhece o tipo de link. Canal sem aba -> playlists + todos os vídeos do canal;
    qualquer outro (vídeo, playlist, aba /videos, /shorts, youtu.be...) segue como está."""
    url = url.strip()
    if not url.startswith("http"):
        url = "https://" + url
    m = CHANNEL_RE.match(url)
    if m:
        root = f"https://www.youtube.com/{m.group(1)}"
        return [root + "/playlists", root + "/videos"]
    return [url]


# ---------- leitura de links ----------

def flat_extract(url):
    # lang=pt: sem isso o YouTube devolve títulos traduzidos para inglês na listagem,
    # diferentes do título original usado no nome do arquivo
    with yt_dlp.YoutubeDL({**base_opts(), "extract_flat": "in_playlist", "skip_download": True,
                           "extractor_args": {"youtube": {"lang": ["pt"]}}}) as ydl:
        return ydl.extract_info(url, download=False)


def video_entries(info):
    out = []
    for e in info.get("entries") or []:
        if not e or e.get("title") in ("[Private video]", "[Deleted video]"):
            continue
        vid = e.get("id")
        out.append({
            "id": vid,
            # Sem título na listagem = vídeo removido/indisponível no YouTube
            "title": e.get("title") or f"[Indisponível] {vid}",
            "unavailable": not e.get("title"),
            "url": e.get("url") or f"https://www.youtube.com/watch?v={vid}",
            "duration": e.get("duration"),
        })
    return out


def thumb(entry):
    thumbs = entry.get("thumbnails") or []
    return thumbs[-1]["url"] if thumbs else None


LOOSE = "Vídeos avulsos"


def scan_one(url):
    """Lê um link (canal, playlist ou vídeo) e devolve a lista de playlists com seus vídeos."""
    info = flat_extract(url)
    entries = [e for e in (info.get("entries") or []) if e]
    # Aba de playlists de um canal: cada entrada é uma playlist
    is_playlist_list = entries and all("list=" in (e.get("url") or "") and "watch?" not in (e.get("url") or "")
                                       for e in entries)
    if is_playlist_list:
        def load(e):
            try:
                vids = video_entries(flat_extract(e["url"]))
            except Exception:
                vids = []
            return {"title": e.get("title"), "kind": "Playlist", "url": e["url"], "thumbnail": thumb(e), "videos": vids}
        with ThreadPoolExecutor(8) as ex:
            return list(ex.map(load, entries))

    if info.get("_type") == "playlist":
        # Aba de um canal (/videos, /shorts, /streams) ou playlist comum
        tab = re.search(r"/(videos|shorts|streams)/?$", url)
        if tab:
            name = info.get("channel") or info.get("uploader") or re.sub(r" - \w+$", "", info.get("title") or "")
            label = {"videos": "Vídeos", "shorts": "Shorts", "streams": "Lives"}[tab.group(1)]
            return [{"title": f"{name} - {label}", "kind": f"Canal · {label}", "url": url,
                     "thumbnail": thumb(info), "videos": video_entries(info)}]
        return [{"title": info.get("title"), "kind": "Playlist", "url": url, "thumbnail": thumb(info),
                 "videos": video_entries(info)}]

    # Vídeo único: agrupa em "Vídeos avulsos"
    return [{"title": LOOSE, "kind": "Vídeo", "url": url, "thumbnail": info.get("thumbnail"),
             "videos": [{"id": info.get("id"), "title": info.get("title"), "url": info.get("webpage_url") or url,
                         "duration": info.get("duration")}]}]


def _try(fn, *args):
    try:
        return fn(*args)
    except Exception as e:
        return e


# ---------- erros em português ----------

ERROR_REASONS = [
    ("account associated with this video has been terminated", "Removido do YouTube (conta do autor encerrada)"),
    ("copyright", "Removido do YouTube por direitos autorais"),
    ("private video", "Vídeo privado"),
    ("video unavailable", "Vídeo indisponível no YouTube"),
    ("confirm your age", "Restrito por idade (precisa de login)"),
    ("not a bot", "YouTube bloqueou temporariamente; tente de novo em alguns minutos"),
    ("não é um bot", "YouTube bloqueou temporariamente; tente de novo em alguns minutos"),
    ("http error 429", "Muitos pedidos; diminua os simultâneos e tente de novo"),
    ("http error 403", "Acesso negado pelo YouTube; tente de novo"),
    ("timed out", "Conexão expirou; tente de novo"),
    ("ffmpeg", "Falha na conversão (FFmpeg)"),
]
# Erros que não adianta tentar de novo
PERMANENT = ("Removido", "privado", "indisponível", "idade")


def friendly(msg):
    low = msg.lower()
    for needle, text in ERROR_REASONS:
        if needle in low:
            return text
    return re.sub(r"^ERROR:\s*(\[[^\]]+\]\s*)*", "", msg)[:200]


def is_permanent(error):
    return any(p in error for p in PERMANENT)


class TaskLogger:
    """Recebe as mensagens do yt-dlp e guarda o último erro na tarefa."""
    def __init__(self, task):
        self.task = task

    def debug(self, msg): pass
    def info(self, msg): pass
    def warning(self, msg): pass

    def error(self, msg):
        self.task["error"] = friendly(msg)


# ---------- opções de download ----------

def media_opts(fmt, quality, browser=None):
    opts = {
        **base_opts(),
        "windowsfilenames": True,
        "concurrent_fragment_downloads": 4,
        "retries": 10,
        "fragment_retries": 10,
        "writethumbnail": HAS_FFPROBE,
        # Ritmo cuidadoso: pausa aleatória antes de cada vídeo e entre pedidos ao YouTube
        "sleep_interval": 2,
        "max_sleep_interval": 6,
        "sleep_interval_requests": 1,
    }
    if browser in BROWSERS and "cookiefile" not in opts:
        # Usa o login do YouTube que já está no navegador (bem menos bloqueios)
        opts["cookiesfrombrowser"] = (browser,)
    if fmt == "mp3":
        opts["format"] = "bestaudio/best"
        opts["postprocessors"] = [
            {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": quality or "320"},
            {"key": "FFmpegMetadata"},
        ]
    else:
        # Maior resolução possível (até o limite), preferindo H.264 + AAC para abrir em qualquer player
        res = "res" if quality in (None, "", "best") else f"res:{quality}"
        opts["format"] = "bv*+ba/b"
        opts["format_sort"] = [res, "vcodec:h264", "acodec:aac"]
        opts["merge_output_format"] = "mp4"
        opts["postprocessors"] = [
            {"key": "FFmpegMetadata"},
        ]
    if HAS_FFPROBE:
        opts["postprocessors"].append({"key": "EmbedThumbnail"})
    return opts


def local_opts(fmt, quality, out_dir, folder, task, browser=None):
    def hook(d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                task["progress"] = round(d.get("downloaded_bytes", 0) * 100 / total, 1)
            task["speed"] = d.get("_speed_str", "").strip()
            task["status"] = "baixando"
        elif d["status"] == "finished":
            task["status"] = "convertendo"
            task["progress"] = 100

    return {
        **media_opts(fmt, quality, browser),
        "outtmpl": os.path.join(folder, "%(title)s.%(ext)s"),
        "progress_hooks": [hook],
        "logger": TaskLogger(task),
        # Um único registro por pasta de destino: o mesmo vídeo nunca é baixado duas vezes
        "download_archive": os.path.join(out_dir, f".baixados_{fmt}.txt"),
    }


# ---------- rotas ----------

@app.route("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/config")
def config():
    source, lines = cookie_source()
    return jsonify(app=APP_NAME, author=AUTHOR, mode="cloud" if CLOUD else "local",
                   cookies={"source": source, "count": len(lines)},
                   outDir=None if CLOUD else DEFAULT_OUT, parallel=DEFAULT_PARALLEL, maxParallel=MAX_PARALLEL,
                   ffmpeg=bool(FFMPEG or shutil.which("ffmpeg")))


@app.post("/api/scan")
def scan():
    links = [u.strip() for u in re.split(r"[\s,]+", request.json.get("url", "")) if u.strip()]
    urls = list(dict.fromkeys(u for link in links for u in expand_url(link)))
    if not urls:
        return jsonify(error="Cole pelo menos um link do YouTube."), 400
    bad = [u for u in urls if not is_youtube(u)]
    if bad:
        return jsonify(error=f"Só links do YouTube: {', '.join(bad)}"), 400

    playlists, errors = [], []
    with ThreadPoolExecutor(4) as ex:
        for url, res in zip(urls, ex.map(lambda u: _try(scan_one, u), urls)):
            if isinstance(res, Exception):
                errors.append(f"{url}: {friendly(str(res))}")
            else:
                playlists.extend(res)

    # Junta vários vídeos avulsos num único grupo; abas de canal vão por último para que
    # vídeos que já estão em playlists fiquem na pasta da playlist (e os outros caiam aqui)
    loose = [p for p in playlists if p["title"] == LOOSE]
    playlists = ([p for p in playlists if p["kind"] == "Playlist"] +
                 [p for p in playlists if p["kind"].startswith("Canal")])
    if loose:
        playlists.append({"title": LOOSE, "kind": "Vídeo", "url": "", "thumbnail": loose[0]["thumbnail"],
                          "videos": [v for p in loose for v in p["videos"]]})
    if not playlists:
        return jsonify(error="; ".join(errors) or "Nada encontrado."), 400
    unique = len({v["id"] for p in playlists for v in p["videos"]})
    total = sum(len(p["videos"]) for p in playlists)
    return jsonify(playlists=playlists, errors=errors, unique=unique, total=total)


# --- modo nuvem: um arquivo por requisição, enviado ao navegador ---

@app.get("/api/file")
def file():
    url = request.args.get("url", "")
    fmt = "mp4" if request.args.get("format") == "mp4" else "mp3"
    quality = request.args.get("quality")
    if not is_youtube(url):
        return jsonify(error="Só links do YouTube."), 400

    tmp = tempfile.mkdtemp(prefix="ressoa-")
    task = {"error": ""}
    opts = {**media_opts(fmt, quality), "outtmpl": os.path.join(tmp, "%(title)s.%(ext)s"),
            "logger": TaskLogger(task), "noplaylist": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            code = ydl.download([url])
    except Exception as e:
        task["error"] = friendly(str(e))
        code = 1
    files = glob.glob(os.path.join(tmp, f"*.{fmt}"))
    if code or not files:
        shutil.rmtree(tmp, ignore_errors=True)
        error = task["error"] or "Falha desconhecida"
        return jsonify(error=error, permanent=is_permanent(error)), 422

    path = files[0]
    name = os.path.basename(path)

    def stream():
        try:
            with open(path, "rb") as f:
                while chunk := f.read(256 * 1024):
                    yield chunk
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    return Response(stream(), mimetype="audio/mpeg" if fmt == "mp3" else "video/mp4", headers={
        "Content-Length": str(os.path.getsize(path)),
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}",
        "X-Filename": quote(name),
        "Access-Control-Expose-Headers": "X-Filename, Content-Length",
    })


# --- modo local: o servidor grava direto na pasta Downloads ---

def is_block(error):
    return "bloqueou" in error or "Muitos pedidos" in error


def wait_while_paused(job):
    while not job["cancelled"] and time.time() < job["pausedUntil"]:
        time.sleep(1)


def attempt(task, job):
    task.update(status="iniciando", progress=0, error="", speed="")
    try:
        opts = local_opts(job["format"], job["quality"], job["outDir"], task["folder"], task, job.get("browser"))
        with yt_dlp.YoutubeDL(opts) as ydl:
            code = ydl.download([task["url"]])
        return code == 0
    except Exception as e:
        task["error"] = friendly(str(e))
        return False


def run_task(task, job):
    os.makedirs(task["folder"], exist_ok=True)
    while True:
        wait_while_paused(job)
        if job["cancelled"]:
            task.update(status="na fila", progress=0)
            return
        if attempt(task, job):
            task.update(status="concluído", progress=100, error="")
            job["blocks"] = 0
            return
        task["error"] = task["error"] or "Falha desconhecida"
        if is_block(task["error"]) and job["blocks"] < len(BLOCK_BACKOFF):
            # Bloqueio do YouTube: pausa o lote inteiro e devolve o vídeo para a fila
            with jobs_lock:
                if time.time() >= job["pausedUntil"]:
                    job["pausedUntil"] = time.time() + BLOCK_BACKOFF[job["blocks"]]
                    job["blocks"] += 1
            task.update(status="na fila", progress=0, error="Aguardando o YouTube liberar")
            continue
        task.update(status="erro", permanent=is_permanent(task["error"]))
        return


def submit(job, tasks):
    pool = ThreadPoolExecutor(job["parallel"])
    for t in tasks:
        t.update(status="na fila", progress=0, error="", speed="")
        pool.submit(run_task, t, job)
    pool.shutdown(wait=False)


def local_only():
    if CLOUD:
        return jsonify(error="Disponível só no modo local."), 404


@app.post("/api/download")
def download():
    if CLOUD:
        return local_only()
    data = request.json
    fmt = "mp4" if data.get("format") == "mp4" else "mp3"
    quality = data.get("quality")
    out_dir = data.get("outDir") or DEFAULT_OUT
    parallel = max(1, min(MAX_PARALLEL, int(data.get("parallel") or DEFAULT_PARALLEL)))
    os.makedirs(out_dir, exist_ok=True)

    # Evita repetidas: mesmo vídeo em várias playlists, ou mesmo título já salvo na pasta
    on_disk = existing_titles(out_dir, fmt)
    done_ids = archived_ids(out_dir, fmt)
    seen_ids, seen_titles = {}, {}
    tasks = []
    for pl in data.get("playlists", []):
        folder = os.path.join(out_dir, safe_name(pl["title"]))
        for v in pl["videos"]:
            key = title_key(v["title"]) or v["id"]  # título só com emoji/símbolos: usa o ID
            task = {"id": uuid.uuid4().hex[:8], "title": v["title"], "url": v["url"],
                    "playlist": pl["title"], "folder": folder,
                    "status": "na fila", "progress": 0, "speed": "", "error": ""}
            if v["id"] in seen_ids:
                task.update(status="pulado", progress=100, error=f"Repetido (já está em {seen_ids[v['id']]})")
            elif v["id"] in done_ids:
                task.update(status="pulado", progress=100, error="Já baixado antes nesta pasta")
            elif key in on_disk:
                task.update(status="pulado", progress=100, error="Já existe na pasta")
            elif key in seen_titles:
                task.update(status="pulado", progress=100, error=f"Mesmo título já está em {seen_titles[key]}")
            seen_ids.setdefault(v["id"], pl["title"])
            seen_titles.setdefault(key, pl["title"])
            tasks.append(task)

    job_id = uuid.uuid4().hex[:10]
    browser = data.get("browser") if data.get("browser") in BROWSERS else None
    job = {"tasks": tasks, "outDir": out_dir, "format": fmt, "quality": quality, "parallel": parallel,
           "browser": browser, "pausedUntil": 0, "blocks": 0, "cancelled": False}
    with jobs_lock:
        jobs[job_id] = job
    submit(job, [t for t in tasks if t["status"] == "na fila"])
    skipped = sum(t["status"] == "pulado" for t in tasks)
    return jsonify(jobId=job_id, outDir=out_dir, total=len(tasks), skipped=skipped)


@app.post("/api/jobs/<job_id>/retry")
def retry(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify(error="Lote não encontrado"), 404
    # Tenta de novo os erros temporários e, se o lote foi parado, retoma a fila
    failed = [t for t in job["tasks"] if (t["status"] == "erro" and not t.get("permanent"))
              or (job["cancelled"] and t["status"] == "na fila")]
    job.update(cancelled=False, pausedUntil=0, blocks=0)
    submit(job, failed)
    return jsonify(retried=len(failed))


@app.post("/api/jobs/<job_id>/cancel")
def cancel(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify(error="Lote não encontrado"), 404
    job["cancelled"] = True  # quem já está baixando termina; a fila para
    return jsonify(ok=True)


@app.get("/api/jobs/<job_id>")
def job_status(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify(error="Lote não encontrado"), 404
    return jsonify({**job, "pauseLeft": max(0, round(job["pausedUntil"] - time.time()))})


@app.post("/api/open-folder")
def open_folder():
    if CLOUD:
        return local_only()
    path = request.json.get("path") or DEFAULT_OUT
    os.makedirs(path, exist_ok=True)
    os.startfile(path)
    return jsonify(ok=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    if not os.environ.get("NO_BROWSER"):
        threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(host="127.0.0.1", port=port, threaded=True)
