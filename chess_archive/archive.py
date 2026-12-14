from __future__ import annotations
import hashlib, io, json, sqlite3, time, zipfile
from pathlib import Path
try:
    import chess.pgn
except ImportError as exc:
    raise RuntimeError("Instale python-chess: python -m pip install chess==1.9.4") from exc

SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS imports(id INTEGER PRIMARY KEY, started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, finished_at TEXT, source_path TEXT NOT NULL, files_seen INTEGER NOT NULL DEFAULT 0, games_read INTEGER NOT NULL DEFAULT 0, games_added INTEGER NOT NULL DEFAULT 0, duplicates INTEGER NOT NULL DEFAULT 0, invalid_games INTEGER NOT NULL DEFAULT 0, errors INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'running', details TEXT);
CREATE TABLE IF NOT EXISTS sources(id INTEGER PRIMARY KEY, import_id INTEGER NOT NULL REFERENCES imports(id) ON DELETE CASCADE, path TEXT NOT NULL, file_size INTEGER NOT NULL DEFAULT 0, games_read INTEGER NOT NULL DEFAULT 0, games_added INTEGER NOT NULL DEFAULT 0, duplicates INTEGER NOT NULL DEFAULT 0, invalid_games INTEGER NOT NULL DEFAULT 0, error TEXT);
CREATE TABLE IF NOT EXISTS games(id INTEGER PRIMARY KEY, fingerprint TEXT NOT NULL UNIQUE, pgn TEXT NOT NULL, white TEXT NOT NULL DEFAULT '?', black TEXT NOT NULL DEFAULT '?', result TEXT NOT NULL DEFAULT '*', event TEXT NOT NULL DEFAULT '?', site TEXT NOT NULL DEFAULT '?', date TEXT NOT NULL DEFAULT '????.??.??', eco TEXT NOT NULL DEFAULT '', white_elo INTEGER, black_elo INTEGER, time_control TEXT NOT NULL DEFAULT '', time_class TEXT NOT NULL DEFAULT 'unknown', ply_count INTEGER NOT NULL DEFAULT 0, imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS game_sources(game_id INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE, source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE, PRIMARY KEY(game_id,source_id));
CREATE TABLE IF NOT EXISTS experiments(id INTEGER PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, filter_json TEXT NOT NULL, game_count INTEGER NOT NULL, pgn_path TEXT NOT NULL, fingerprint TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_games_players ON games(white,black);
CREATE INDEX IF NOT EXISTS idx_games_date ON games(date);
CREATE INDEX IF NOT EXISTS idx_games_result ON games(result);
CREATE INDEX IF NOT EXISTS idx_games_elo ON games(white_elo,black_elo);
CREATE INDEX IF NOT EXISTS idx_game_sources_source ON game_sources(source_id);
"""

class ChessArchive:
    def __init__(self, db_path):
        self.db_path=Path(db_path).resolve(); self.db_path.parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(self.db_path,timeout=30); self.db.row_factory=sqlite3.Row
        for pragma in ("PRAGMA foreign_keys=ON", "PRAGMA journal_mode=WAL", "PRAGMA synchronous=NORMAL"):
            pragma_cursor = self.db.execute(pragma)
            pragma_cursor.close()
        schema_cursor = self.db.executescript(SCHEMA)
        schema_cursor.close()
        self.db.commit()
        cols={r["name"] for r in self.db.execute("PRAGMA table_info(games)")}
        if "time_control" not in cols:
            self.db.execute("ALTER TABLE games ADD COLUMN time_control TEXT NOT NULL DEFAULT ''")
            self.db.commit()
        cols={r["name"] for r in self.db.execute("PRAGMA table_info(games)")}
        if "time_class" not in cols:
            self.db.execute("ALTER TABLE games ADD COLUMN time_class TEXT NOT NULL DEFAULT 'unknown'")
            self.db.commit()
        self.db.execute("CREATE INDEX IF NOT EXISTS idx_games_time_control ON games(time_control)")
        self.db.execute("CREATE INDEX IF NOT EXISTS idx_games_time_class ON games(time_class)")
        self.db.execute("""CREATE TABLE IF NOT EXISTS personalities(
            id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, description TEXT NOT NULL DEFAULT '',
            reference_elo_min INTEGER, reference_elo_max INTEGER, dataset_filter_json TEXT NOT NULL DEFAULT '{}',
            network_path TEXT NOT NULL DEFAULT '', book_path TEXT NOT NULL DEFAULT '', engine_path TEXT NOT NULL DEFAULT '',
            uci_options_json TEXT NOT NULL DEFAULT '{}', search_limit TEXT NOT NULL DEFAULT '',
            measured_elo REAL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        self.db.commit()
        self.backfill_time_controls()
    def backfill_time_controls(self):
        rows=self.db.execute("SELECT id,pgn FROM games WHERE time_control='' OR (time_class='unknown' AND pgn LIKE '%[TimeControl %')").fetchall()
        for row in rows:
            try:
                game=chess.pgn.read_game(io.StringIO(row["pgn"]))
                tc=game.headers.get("TimeControl","") if game else ""
                self.db.execute("UPDATE games SET time_control=?,time_class=? WHERE id=?",(tc,self.classify_time_control(tc),row["id"]))
            except Exception:
                continue
        self.db.commit()
    @staticmethod
    def classify_time_control(value):
        raw=str(value or "").strip()
        if not raw or raw in ("?","-","*"): return "unknown"
        # PGN TimeControl: segundos+incremento; formatos multiestágio usam o último estágio.
        first=raw.split(":")[0].split("/")[-1]
        try: seconds=float(first.split("+")[0])
        except (TypeError,ValueError): return "unknown"
        if seconds < 180: return "bullet"
        if seconds < 600: return "blitz"
        if seconds <= 3600: return "rapid"
        return "classical"
    def player_catalog(self, query="", limit=5000):
        q=str(query or "").strip()
        rows=self.db.execute("""SELECT name,SUM(white_games) white_games,SUM(black_games) black_games,
            SUM(white_games+black_games) total_games FROM (
            SELECT white name,COUNT(*) white_games,0 black_games FROM games WHERE white<>'?' GROUP BY white
            UNION ALL SELECT black name,0 white_games,COUNT(*) black_games FROM games WHERE black<>'?' GROUP BY black
            ) WHERE name LIKE ? GROUP BY name ORDER BY total_games DESC,name COLLATE NOCASE LIMIT ?""",
            ("%"+q+"%",max(1,min(int(limit),5000)))).fetchall()
        return [dict(r) for r in rows]
    def close(self): self.db.close()
    def __enter__(self): return self
    def __exit__(self,*args): self.close()
    @staticmethod
    def _elo(value):
        try: return int(value)
        except (TypeError,ValueError): return None
    @staticmethod
    def _pgn(game): return game.accept(chess.pgn.StringExporter(headers=True,variations=True,comments=True))
    @staticmethod
    def _fingerprint(game,pgn):
        headers="\n".join(f'[{k} "{str(v).replace(chr(34),chr(39))}"]' for k,v in sorted(game.headers.items()))
        return hashlib.sha256((headers+"\n"+" ".join(pgn.split())).encode("utf-8","replace")).hexdigest()
    def _read_stream(self,stream,label,import_id,progress=None):
        cur=self.db.cursor(); cur.execute("INSERT INTO sources(import_id,path) VALUES(?,?)",(import_id,label)); source_id=cur.lastrowid
        counts={"read":0,"added":0,"duplicates":0,"invalid":0}; pending=0
        while True:
            game=chess.pgn.read_game(stream)
            if game is None: break
            counts["read"]+=1
            if game.errors: counts["invalid"]+=1; continue
            pgn=self._pgn(game); fp=self._fingerprint(game,pgn); h=game.headers
            vals=(fp,pgn,h.get("White","?"),h.get("Black","?"),h.get("Result","*"),h.get("Event","?"),h.get("Site","?"),h.get("Date","????.??.??"),h.get("ECO",""),self._elo(h.get("WhiteElo")),self._elo(h.get("BlackElo")),h.get("TimeControl",""),self.classify_time_control(h.get("TimeControl","")),game.end().board().ply())
            cur.execute("INSERT OR IGNORE INTO games(fingerprint,pgn,white,black,result,event,site,date,eco,white_elo,black_elo,time_control,time_class,ply_count) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",vals)
            if cur.rowcount: gid=cur.lastrowid; counts["added"]+=1
            else: gid=cur.execute("SELECT id FROM games WHERE fingerprint=?",(fp,)).fetchone()["id"]; counts["duplicates"]+=1
            cur.execute("INSERT OR IGNORE INTO game_sources(game_id,source_id) VALUES(?,?)",(gid,source_id)); pending+=1
            if pending>=300:
                cur.close()
                self.db.commit()
                cur=self.db.cursor()
                pending=0
            if counts["read"]%250==0:
                print("    "+label+": "+str(counts["read"])+" lidas | "+str(counts["added"])+" novas | "+str(counts["duplicates"])+" duplicadas",flush=True)
                if progress is not None: progress({"phase":"reading","file":label,"file_games":counts["read"],"games_read":counts["read"],"games_added":counts["added"],"duplicates":counts["duplicates"]})
        cur.close()
        self.db.commit()
        cur=self.db.cursor()
        cur.execute("UPDATE sources SET games_read=?,games_added=?,duplicates=?,invalid_games=? WHERE id=?",(counts["read"],counts["added"],counts["duplicates"],counts["invalid"],source_id))
        cur.close()
        self.db.commit()
        return counts
    def import_path(self,path,progress=None):
        """Importa PGNs soltos e PGNs dentro de ZIPs, inclusive ZIPs de uma pasta."""
        path=Path(path).expanduser().resolve()
        if not path.exists(): raise FileNotFoundError(path)
        if path.is_file() and path.suffix.lower() not in (".pgn",".zip"):
            raise ValueError("Selecione um arquivo PGN, ZIP ou uma pasta que contenha esses arquivos.")

        # Uma pasta pode conter vários ZIPs e PGNs, inclusive em subpastas.
        if path.is_dir():
            inputs=sorted(
                (p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in (".pgn",".zip")),
                key=lambda p: str(p).lower()
            )
        else:
            inputs=[path]

        import_cursor = self.db.cursor()
        import_cursor.execute("INSERT INTO imports(source_path) VALUES(?)", (str(path),))
        iid = import_cursor.lastrowid
        import_cursor.close()
        self.db.commit()
        total={"files":0,"read":0,"added":0,"duplicates":0,"invalid":0,"errors":0}
        details=[]

        def report(info):
            if progress is not None:
                progress(info)

        def consume(label,stream):
            c=self._read_stream(stream,label,iid,progress)
            for key,value in c.items(): total[key]+=value
            total["files"]+=1
            report({"phase":"file_completed","file":label,"files_completed":total["files"],
                    "games_read":total["read"],"games_added":total["added"],
                    "duplicates":total["duplicates"],"invalid":total["invalid"],
                    "errors":total["errors"]})

        def consume_zip(zip_path):
            try:
                with zipfile.ZipFile(zip_path) as zf:
                    members=[m for m in zf.infolist()
                             if not m.is_dir() and Path(m.filename).suffix.lower()==".pgn"]
                    report({"phase":"zip_opened","zip":str(zip_path),"pgn_files":len(members),
                            "games_read":total["read"],"games_added":total["added"]})
                    for index,member in enumerate(members,1):
                        label=str(zip_path)+"!"+member.filename
                        if member.file_size>512*1024*1024:
                            total["errors"]+=1
                            details.append(label+": membro acima de 512 MB")
                            continue
                        print(f"[ZIP {index}/{len(members)}] {label}",flush=True)
                        report({"phase":"reading_zip_member","file":label,"member":index,
                                "members":len(members),"games_read":total["read"],
                                "games_added":total["added"]})
                        try:
                            with zf.open(member) as raw:
                                with io.TextIOWrapper(raw,encoding="utf-8-sig",errors="replace") as stream:
                                    consume(label,stream)
                        except Exception as exc:
                            total["errors"]+=1
                            details.append(label+": "+str(exc))
            except zipfile.BadZipFile as exc:
                total["errors"]+=1
                details.append(str(zip_path)+": ZIP inválido: "+str(exc))
            except Exception as exc:
                total["errors"]+=1
                details.append(str(zip_path)+": "+str(exc))

        status="completed"
        try:
            if not inputs:
                details.append("Nenhum arquivo .pgn ou .zip foi encontrado no caminho informado.")
                status="completed_with_errors"
            for index,item in enumerate(inputs,1):
                report({"phase":"input_started","index":index,"inputs":len(inputs),
                        "path":str(item),"games_read":total["read"],
                        "games_added":total["added"],"duplicates":total["duplicates"]})
                if item.suffix.lower()==".zip":
                    print(f"[ZIP {index}/{len(inputs)}] {item}",flush=True)
                    consume_zip(item)
                else:
                    print(f"[PGN {index}/{len(inputs)}] {item}",flush=True)
                    try:
                        with item.open("r",encoding="utf-8-sig",errors="replace") as stream:
                            consume(str(item),stream)
                    except Exception as exc:
                        total["errors"]+=1
                        details.append(str(item)+": "+str(exc))
            if total["errors"] or total["invalid"] or not inputs:
                status="completed_with_errors"
        except Exception as exc:
            status="failed"
            details.append(str(exc))

        final_cursor = self.db.cursor()
        final_cursor.execute(
            "UPDATE imports SET finished_at=CURRENT_TIMESTAMP,files_seen=?,games_read=?,games_added=?,duplicates=?,invalid_games=?,errors=?,status=?,details=? WHERE id=?",
            (total["files"],total["read"],total["added"],total["duplicates"],
             total["invalid"],total["errors"],status,json.dumps(details,ensure_ascii=False),iid)
        )
        final_cursor.close()
        self.db.commit()
        total.update(import_id=iid,status=status,error_details=details)
        report({"phase":"completed","result":total})
        return total
    def stats(self):
        def q(sql): return self.db.execute(sql).fetchone()[0]
        return {"games":q("SELECT count(*) FROM games"),"sources":q("SELECT count(*) FROM sources"),"imports":q("SELECT count(*) FROM imports"),"players":q("SELECT count(DISTINCT white)+count(DISTINCT black) FROM games")}
    def search(self,filters=None,limit=200,offset=0):
        f=filters or {}; where=[]; args=[]
        for key,col in (("white","white"),("black","black"),("event","event"),("eco","eco"),("result","result")):
            if f.get(key): where.append(col+" LIKE ?"); args.append("%"+str(f[key])+"%")
        if f.get("player"): where.append("(white LIKE ? OR black LIKE ?)"); args.extend(["%"+f["player"]+"%"]*2)
        for key,col,op in (("date_from","date",">="),("date_to","date","<="),("min_elo","white_elo",">="),("max_elo","white_elo","<=")):
            if f.get(key) not in (None,""): where.append(col+op+"?"); args.append(f[key])
        clause=(" WHERE "+" AND ".join(where)) if where else ""
        total=self.db.execute("SELECT count(*) FROM games"+clause,args).fetchone()[0]
        rows=self.db.execute("SELECT id,white,black,result,event,date,eco,white_elo,black_elo,ply_count FROM games"+clause+" ORDER BY id DESC LIMIT ? OFFSET ?",args+[max(1,min(int(limit),1000000)),max(0,int(offset))]).fetchall()
        return {"total":total,"games":[dict(r) for r in rows]}
    def export_selection(self,filters,name):
        f=filters or {}; where=[]; args=[]
        for key,col in (("white","white"),("black","black"),("event","event"),("eco","eco"),("result","result")):
            if f.get(key): where.append(col+" LIKE ?"); args.append("%"+str(f[key])+"%")
        if f.get("player"):
            where.append("(white LIKE ? OR black LIKE ?)")
            args.extend(["%"+str(f["player"])+"%"]*2)
        for key,col,op in (("date_from","date",">="),("date_to","date","<="),("min_elo","white_elo",">="),("max_elo","white_elo","<=")):
            if f.get(key) not in (None,""):
                where.append(col+op+"?")
                args.append(f[key])
        clause=(" WHERE "+" AND ".join(where)) if where else ""
        count_cursor=self.db.execute("SELECT count(*) FROM games"+clause,args)
        total=count_cursor.fetchone()[0]
        count_cursor.close()
        if total>1000000: raise ValueError("Seleção acima de um milhão de partidas; divida por filtros.")
        if not total: raise ValueError("Nenhuma partida corresponde aos filtros.")
        safe="".join(c for c in name if c.isalnum() or c in "-_ ").strip() or time.strftime("experimento_%Y%m%d_%H%M%S")
        out=Path("training_runs")/safe
        out.mkdir(parents=True,exist_ok=True)
        target=out/"selected_games.pgn"
        digest=hashlib.sha256()
        export_cursor=self.db.execute("SELECT fingerprint,pgn FROM games"+clause+" ORDER BY id",args)
        with target.open("w",encoding="utf-8",newline="\n") as dst:
            for row in export_cursor:
                dst.write(row["pgn"]+"\n\n")
                digest.update(row["fingerprint"].encode())
        export_cursor.close()
        fp=digest.hexdigest()
        experiment_cursor=self.db.cursor()
        experiment_cursor.execute("INSERT INTO experiments(name,filter_json,game_count,pgn_path,fingerprint) VALUES(?,?,?,?,?)",
            (safe,json.dumps(filters,ensure_ascii=False),total,str(target.resolve()),fp))
        experiment_cursor.close()
        self.db.commit()
        return {"count":total,"path":str(target.resolve()),"fingerprint":fp}
