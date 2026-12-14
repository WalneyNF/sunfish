#!/usr/bin/env python3
"""Local-only web controller for Sunfish NNUE data preparation and training."""
from __future__ import annotations
import json, os, subprocess, sys, threading, time, zipfile, io, tempfile, shutil
from pathlib import Path, PurePosixPath
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "neural_studio"
LOCK = threading.RLock()
JOB = {"id": None, "stage": "idle", "running": False, "returncode": None,
       "command": [], "log": [], "log_base": 0, "started": None, "ended": None, "process": None}

def add_log(line):
    with LOCK:
        JOB["log"].append(line.rstrip("\r\n"))
        if len(JOB["log"]) > 4000:
            dropped = len(JOB["log"]) - 4000
            JOB["log"] = JOB["log"][dropped:]
            JOB["log_base"] += dropped

def run_job(stage, command, cwd, cleanup=None):
    add_log("$ " + subprocess.list2cmdline(command))
    try:
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        proc = subprocess.Popen(command, cwd=str(cwd), stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", bufsize=1,
                                creationflags=flags)
        with LOCK: JOB["process"] = proc
        assert proc.stdout is not None
        for line in proc.stdout:
            add_log(line)
        code = proc.wait()
        add_log("Processo finalizado com código " + str(code))
    except Exception as exc:
        code = -1
        add_log("ERRO: " + repr(exc))
    finally:
        if cleanup:
            shutil.rmtree(cleanup, ignore_errors=True)
        with LOCK:
            JOB.update(running=False, returncode=code, ended=time.time(), process=None)

def start(stage, command, cleanup=None):
    with LOCK:
        if JOB["running"]:
            raise ValueError("Já existe uma tarefa em execução.")
        JOB.update(id=str(int(time.time() * 1000)), stage=stage, running=True,
                   returncode=None, command=command, started=time.time(),
                   ended=None, process=None, log=[], log_base=0)
    t = threading.Thread(target=run_job, args=(stage, command, ROOT, cleanup), daemon=True)
    t.start()

def pgn_members(archive):
    with zipfile.ZipFile(archive) as zf:
        return [info for info in zf.infolist()
                if not info.is_dir() and info.filename.lower().endswith(".pgn")]

def count_pgn_stream(stream, chess_pgn):
    total = 0
    while chess_pgn.read_game(stream) is not None:
        total += 1
    return total

def stage_pgn_folder(source, destination):
    source = Path(source)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    if source.is_file():
        loose = [source] if source.suffix.lower() == ".pgn" else []
        archives = [source] if source.suffix.lower() == ".zip" else []
    else:
        loose = sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower() == ".pgn")
        archives = sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower() == ".zip")
    copied = 0
    for file_path in loose:
        relative = Path(file_path.name) if source.is_file() else file_path.relative_to(source)
        target = destination / "loose" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file_path, target)
        copied += 1
    for archive_index, archive in enumerate(archives, 1):
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                if info.is_dir() or not info.filename.lower().endswith(".pgn"):
                    continue
                member = PurePosixPath(info.filename)
                if member.is_absolute() or ".." in member.parts:
                    add_log("Ignorado caminho inseguro no ZIP: " + info.filename)
                    continue
                target = destination / f"zip_{archive_index}_{archive.stem}" / Path(*member.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, target.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                copied += 1
    return copied

def safe_path(value, must_exist=False):
    p = Path(value).expanduser()
    if not p.is_absolute():
        p = ROOT / p
    p = p.resolve()
    if must_exist and not p.exists():
        raise ValueError("Caminho não encontrado: " + str(p))
    return p

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB), **kwargs)
    def log_message(self, fmt, *args):
        print("[web] " + (fmt % args), flush=True)
    def send_json(self, obj, status=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status); self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw))); self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(raw)
    def read_json(self):
        n = int(self.headers.get("Content-Length", "0"))
        if n > 65536: raise ValueError("Requisição muito grande.")
        return json.loads(self.rfile.read(n).decode("utf-8"))
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/status":
            with LOCK:
                data = {k:v for k,v in JOB.items() if k != "process"}
                if JOB["started"]: data["elapsed"] = int((JOB["ended"] or time.time()) - JOB["started"])
            return self.send_json(data)
        if path == "/api/browse":
            base = safe_path(self.headers.get("X-Path", str(ROOT)))
            if not base.is_dir(): return self.send_json({"error":"Informe uma pasta válida."},400)
            items=[]
            try:
                for p in sorted(base.iterdir(), key=lambda x:(not x.is_dir(), x.name.lower()))[:300]:
                    items.append({"name":p.name,"path":str(p),"directory":p.is_dir()})
            except OSError as e: return self.send_json({"error":str(e)},400)
            return self.send_json({"current":str(base),"parent":str(base.parent),"items":items})
        if path == "/api/health":
            return self.send_json({"ok":True,"root":str(ROOT),"python":sys.executable})
        return super().do_GET()
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            data = self.read_json()
            if path == "/api/scan":
                folder = safe_path(data.get("pgn_folder",""), True)
                if not (folder.is_dir() or (folder.is_file() and folder.suffix.lower() in (".zip", ".pgn"))):
                    raise ValueError("Selecione uma pasta, um arquivo ZIP ou um PGN.")
                if folder.is_file():
                    loose = [folder] if folder.suffix.lower() == ".pgn" else []
                    archives = [folder] if folder.suffix.lower() == ".zip" else []
                else:
                    loose = sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() == ".pgn")
                    archives = sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() == ".zip")
                total_files = len(loose)
                total_games = 0
                samples = [str(p) for p in loose[:8]]
                try:
                    import chess.pgn
                    for file_path in loose:
                        with file_path.open("r", encoding="utf-8-sig", errors="replace") as stream:
                            total_games += count_pgn_stream(stream, chess.pgn)
                    for archive in archives:
                        with zipfile.ZipFile(archive) as zf:
                            for info in zf.infolist():
                                if info.is_dir() or not info.filename.lower().endswith(".pgn"):
                                    continue
                                total_files += 1
                                if len(samples) < 8:
                                    samples.append(str(archive) + " :: " + info.filename)
                                with zf.open(info, "r") as raw:
                                    with io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace") as stream:
                                        total_games += count_pgn_stream(stream, chess.pgn)
                except ImportError:
                    total_games = None
                except (zipfile.BadZipFile, OSError) as exc:
                    raise ValueError("Não foi possível ler a origem PGN/ZIP: " + str(exc))
                return self.send_json({"files":total_files,"archives":len(archives),"games":total_games,
                                       "folder":str(folder),"sample":samples})
            if path == "/api/prepare":
                pgn = safe_path(data.get("pgn_folder",""), True)
                sf = safe_path(data.get("stockfish",""), True)
                if not (pgn.is_dir() or (pgn.is_file() and pgn.suffix.lower() in (".zip", ".pgn"))) or not sf.is_file(): raise ValueError("Selecione uma pasta, um arquivo ZIP/PGN válido e o executável Stockfish.")
                name = "".join(c for c in data.get("experiment","dataset_completo") if c.isalnum() or c in "-_").strip("._")
                if not name: raise ValueError("Nome do experimento inválido.")
                outdir = ROOT / "training_runs" / name
                outdir.mkdir(parents=True,exist_ok=True)
                out = outdir / (name + "_train.jsonl.zst")
                staging = tempfile.mkdtemp(prefix="sunfish_pgn_")
                try:
                    staged_count = stage_pgn_folder(pgn, staging)
                    if staged_count == 0:
                        shutil.rmtree(staging, ignore_errors=True)
                        raise ValueError("Nenhum arquivo .pgn foi encontrado diretamente ou dentro dos ZIPs desta pasta.")
                    staged_pgn = Path(staging)
                    cmd=[sys.executable,str(ROOT/"prepare_pgn_training.py"),"--pgn",str(staged_pgn),
                         "--stockfish",str(sf),"--out",str(out),"--depth",str(int(data.get("depth",10))),
                         "--max-positions",str(int(data.get("max_positions",0))),"--every-plies",str(int(data.get("every_plies",2))),
                         "--min-ply",str(int(data.get("min_ply",8))),"--threads",str(int(data.get("sf_threads",2))),
                         "--hash",str(int(data.get("hash",256)))]
                    start("Preparando dataset",cmd,cleanup=staging)
                except Exception:
                    shutil.rmtree(staging, ignore_errors=True)
                    raise
                return self.send_json({"ok":True,"output":str(out),"pgn_files_staged":staged_count})
            if path == "/api/train":
                name = "".join(c for c in data.get("experiment","dataset_completo") if c.isalnum() or c in "-_").strip("._")
                if not name: raise ValueError("Nome do experimento inválido.")
                folder=ROOT/"training_runs"/name
                dataset=folder/(name+"_train.jsonl.zst")
                if not dataset.is_file(): raise ValueError("Dataset não encontrado: "+str(dataset))
                network=folder/(name+".sfnn")
                dataset_stat=dataset.stat()
                cache=folder/("cache_%d_%d.pkl" % (dataset_stat.st_size, dataset_stat.st_mtime_ns))
                telemetry=folder/"telemetry"
                log=folder/"training.log"
                cmd=[sys.executable,str(ROOT/"run_training_monitor.py"),"--telemetry-dir",str(telemetry),
                     "--log",str(log),"--", "--data",str(dataset),"--N",str(int(data.get("neurons",128))),
                     "--kb","1","--epochs",str(int(data.get("epochs",10))),"--batch",str(int(data.get("batch",1024))),
                     "--limit",str(int(data.get("train_limit",2000000))),"--losspow",str(float(data.get("losspow",2.6))),
                     "--factor","1","--cache",str(cache),"--out",str(network),"--workers","0",
                     "--threads",str(int(data.get("torch_threads",4))),"--quiet",str(int(data.get("quiet",1))),
                     "--float-out",str(folder/"inspection_float.pkl")]
                start("Treinando rede NNUE",cmd)
                return self.send_json({"ok":True,"network":str(network),"cache":str(cache),
                                       "message":"Treinamento iniciado. A saída .sfnn é compatível com EvalFile do motor."})
            if path == "/api/stop":
                with LOCK: proc=JOB.get("process")
                if proc and proc.poll() is None:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, text=True)
                    else:
                        proc.terminate()
                    add_log("Solicitado encerramento da tarefa e dos processos filhos.")
                    return self.send_json({"ok":True})
                return self.send_json({"error":"Nenhum processo ativo."},409)
            raise ValueError("Endpoint desconhecido.")
        except Exception as exc:
            return self.send_json({"error":str(exc)},400)

if __name__ == "__main__":
    os.chdir(ROOT)
    print("Sunfish NNUE Training Studio: http://127.0.0.1:8765/training.html",flush=True)
    ThreadingHTTPServer(("127.0.0.1",8765),Handler).serve_forever()
