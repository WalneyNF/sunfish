from __future__ import annotations
import json, threading, uuid, webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from .archive import ChessArchive
from .training import PRESETS, build_query, run_safe_sql, create_experiment
DB=Path("chess_archive/library.sqlite3")
ROOT=Path(__file__).resolve().parent
TASKS={}; LOCK=threading.Lock()
def run_import(task_id,path):
    with LOCK: TASKS[task_id]={"status":"running","message":"Importando...","result":None}
    try:
        def report(info):
            with LOCK:
                TASKS[task_id]={"status":"running","message":json.dumps(info,ensure_ascii=False),"result":None}
        with ChessArchive(DB) as db: result=db.import_path(path,progress=report)
        with LOCK: TASKS[task_id]={"status":"completed","message":"Importação concluída","result":result}
    except Exception as exc:
        with LOCK: TASKS[task_id]={"status":"error","message":str(exc),"result":None}
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send_data(self,data,status=200,kind="application/json; charset=utf-8"):
        raw=(json.dumps(data,ensure_ascii=False).encode() if kind.startswith("application/json") else data)
        self.send_response(status); self.send_header("Content-Type",kind); self.send_header("Content-Length",str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        if self.path=="/":
            self.send_data((ROOT/"index.html").read_bytes(),kind="text/html; charset=utf-8"); return
        if self.path=="/training":
            self.send_data((ROOT/"training.html").read_bytes(),kind="text/html; charset=utf-8"); return
        if self.path=="/api/presets":
            self.send_data({"presets":PRESETS}); return
        if self.path.startswith("/api/players"):
            from urllib.parse import urlparse,parse_qs
            query=parse_qs(urlparse(self.path).query).get("q",[""])[0]
            with ChessArchive(DB) as db: self.send_data({"players":db.player_catalog(query)})
            return
        if self.path=="/api/personalities":
            with ChessArchive(DB) as db:
                rows=db.db.execute("SELECT * FROM personalities ORDER BY name COLLATE NOCASE").fetchall()
                self.send_data({"personalities":[dict(r) for r in rows]})
            return
        if self.path=="/api/stats":
            with ChessArchive(DB) as db: self.send_data(db.stats())
            return
        if self.path.startswith("/api/task/"):
            tid=self.path.rsplit("/",1)[-1]
            with LOCK: task=TASKS.get(tid)
            self.send_data(task or {"status":"missing"},404 if task is None else 200); return
        self.send_data({"error":"Rota não encontrada"},404)
    def do_POST(self):
        try:
            data=json.loads(self.rfile.read(int(self.headers.get("Content-Length","0"))) or b"{}")
            if self.path=="/api/import":
                tid=uuid.uuid4().hex
                threading.Thread(target=run_import,args=(tid,data["path"]),daemon=True).start()
                self.send_data({"task_id":tid,"status":"started"}); return
            with ChessArchive(DB) as db:
                if self.path=="/api/personalities/save":
                    p=data; name=str(p.get("name","")).strip()
                    if not name: raise ValueError("Informe o nome da personalidade.")
                    db.db.execute("""INSERT INTO personalities(name,description,reference_elo_min,reference_elo_max,dataset_filter_json,network_path,book_path,engine_path,uci_options_json,search_limit,measured_elo)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET description=excluded.description,reference_elo_min=excluded.reference_elo_min,reference_elo_max=excluded.reference_elo_max,dataset_filter_json=excluded.dataset_filter_json,network_path=excluded.network_path,book_path=excluded.book_path,engine_path=excluded.engine_path,uci_options_json=excluded.uci_options_json,search_limit=excluded.search_limit,measured_elo=excluded.measured_elo,updated_at=CURRENT_TIMESTAMP""",
                    (name,str(p.get("description","")),p.get("reference_elo_min"),p.get("reference_elo_max"),json.dumps(p.get("dataset_filter",{}),ensure_ascii=False),str(p.get("network_path","")),str(p.get("book_path","")),str(p.get("engine_path","")),json.dumps(p.get("uci_options",{}),ensure_ascii=False),str(p.get("search_limit","")),p.get("measured_elo")))
                    db.db.commit(); self.send_data({"saved":True,"name":name}); return
                if self.path=="/api/personalities/delete":
                    db.db.execute("DELETE FROM personalities WHERE name=?",(str(data.get("name","")),)); db.db.commit()
                    self.send_data({"deleted":True}); return
                if self.path=="/api/search": self.send_data(db.search(data.get("filters"),data.get("limit",200),data.get("offset",0))); return
                if self.path=="/api/export": self.send_data(db.export_selection(data.get("filters",{}),data.get("name","experimento"))); return
                if self.path=="/api/advanced-search":
                    query, params = build_query(data.get("spec", {}))
                    count_query = query.split(" ORDER BY ")[0]
                    total = db.db.execute("SELECT count(*) FROM (" + count_query + ")", params).fetchone()[0]
                    rows = db.db.execute(query + " LIMIT ? OFFSET ?", params + [max(1,min(int(data.get("limit",100)),1000)),max(0,int(data.get("offset",0)))]).fetchall()
                    self.send_data({"sql":query,"parameters":params,"total":total,"games":[dict(row) for row in rows]}); return
                if self.path=="/api/sql":
                    sql=data.get("sql","")
                    result=run_safe_sql(db.db,sql,limit=data.get("limit",100))
                    self.send_data(result); return
                if self.path=="/api/create-training":
                    result=create_experiment(db.db,data.get("name","experimento"),data.get("spec",{}),data.get("sql"),seed=int(data.get("seed",42)))
                    self.send_data(result); return
            self.send_data({"error":"Rota não encontrada"},404)
        except Exception as exc: self.send_data({"error":str(exc)},400)
def main():
    import argparse
    global DB
    p=argparse.ArgumentParser(); p.add_argument("--port",type=int,default=8766); p.add_argument("--db",default=str(DB)); a=p.parse_args()
    DB=Path(a.db); server=ThreadingHTTPServer(("127.0.0.1",a.port),Handler)
    url=f"http://127.0.0.1:{a.port}"
    print(f"Biblioteca PGN: {url} | Banco: {DB.resolve()}",flush=True)
    threading.Timer(1.0,lambda:webbrowser.open(url)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__=="__main__": main()
