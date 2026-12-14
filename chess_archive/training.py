from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from pathlib import Path

FIELDS = {
    "white": ("Brancas", "g.white", "text"),
    "black": ("Pretas", "g.black", "text"),
    "event": ("Evento", "g.event", "text"),
    "site": ("Local", "g.site", "text"),
    "eco": ("ECO", "g.eco", "text"),
    "result": ("Resultado", "g.result", "text"),
    "date": ("Data", "g.date", "text"),
    "white_elo": ("Elo das brancas", "g.white_elo", "number"),
    "black_elo": ("Elo das pretas", "g.black_elo", "number"),
    "time_control": ("TimeControl", "g.time_control", "text"),
    "time_class": ("Ritmo", "g.time_class", "text"),
    "ply_count": ("Meios-lances", "g.ply_count", "number"),
}
OPERATORS = {
    "contains": ("LIKE", lambda v: f"%{v}%"),
    "equals": ("=", lambda v: v),
    "not_equals": ("!=", lambda v: v),
    "starts": ("LIKE", lambda v: f"{v}%"),
    "gte": (">=", lambda v: v),
    "lte": ("<=", lambda v: v),
    "gt": (">", lambda v: v),
    "lt": ("<", lambda v: v),
}
PRESETS = [
    {"id":"all","name":"Todas as partidas","description":"Acervo completo, sem filtros.","logic":"AND","conditions":[]},
    {"id":"decisive","name":"Partidas decisivas","description":"Somente vitórias das brancas ou pretas.","logic":"OR","conditions":[{"field":"result","op":"equals","value":"1-0"},{"field":"result","op":"equals","value":"0-1"}]},
    {"id":"draws","name":"Empates","description":"Partidas terminadas em empate.","logic":"AND","conditions":[{"field":"result","op":"equals","value":"1/2-1/2"}]},
    {"id":"long","name":"Partidas longas (60+ lances)","description":"Pelo menos 120 meios-lances.","logic":"AND","conditions":[{"field":"ply_count","op":"gte","value":120}]},
    {"id":"short","name":"Partidas curtas (até 30 lances)","description":"No máximo 60 meios-lances.","logic":"AND","conditions":[{"field":"ply_count","op":"lte","value":60}]},
    {"id":"rated_gm","name":"Partidas com Elo 2500+","description":"Ambos os jogadores com Elo registrado de pelo menos 2500.","logic":"AND","conditions":[{"field":"white_elo","op":"gte","value":2500},{"field":"black_elo","op":"gte","value":2500}]},
    {"id":"modern","name":"Partidas modernas (2010+)","description":"Partidas com data conhecida a partir de 2010.","logic":"AND","conditions":[{"field":"date","op":"gte","value":"2010.01.01"},{"field":"date","op":"not_equals","value":"????.??.??"}]},
    {"id":"maia_1100","name":"Faixa Maia 1100 · 1050–1150","description":"Ambos os jogadores com Elo registrado nessa faixa. É filtro do acervo, não rating da engine.","logic":"AND","conditions":[{"field":"white_elo","op":"gte","value":1050},{"field":"white_elo","op":"lte","value":1150},{"field":"black_elo","op":"gte","value":1050},{"field":"black_elo","op":"lte","value":1150}]},
    {"id":"white_wins","name":"Vitórias das brancas","description":"Partidas com resultado 1-0.","logic":"AND","conditions":[{"field":"result","op":"equals","value":"1-0"}]},
    {"id":"black_wins","name":"Vitórias das pretas","description":"Partidas com resultado 0-1.","logic":"AND","conditions":[{"field":"result","op":"equals","value":"0-1"}]},
    {"id":"eco_a","name":"ECO A · Aberturas de flanco","description":"Partidas classificadas no grupo ECO A.","logic":"AND","conditions":[{"field":"eco","op":"starts","value":"A"}]},
    {"id":"eco_b","name":"ECO B · Defesas semiabertas","description":"Partidas classificadas no grupo ECO B.","logic":"AND","conditions":[{"field":"eco","op":"starts","value":"B"}]},
    {"id":"eco_c","name":"ECO C · Aberturas abertas","description":"Partidas classificadas no grupo ECO C.","logic":"AND","conditions":[{"field":"eco","op":"starts","value":"C"}]},
    {"id":"eco_d","name":"ECO D · Aberturas fechadas","description":"Partidas classificadas no grupo ECO D.","logic":"AND","conditions":[{"field":"eco","op":"starts","value":"D"}]},
    {"id":"eco_e","name":"ECO E · Defesas indianas","description":"Partidas classificadas no grupo ECO E.","logic":"AND","conditions":[{"field":"eco","op":"starts","value":"E"}]},
]

def build_query(spec):
    spec = spec or {}
    logic = str(spec.get("logic", "AND")).upper()
    if logic not in ("AND", "OR"):
        raise ValueError("A lógica deve ser AND ou OR.")
    conditions = spec.get("conditions", [])
    if not isinstance(conditions, list) or len(conditions) > 30:
        raise ValueError("Informe até 30 condições.")
    parts, params = [], []
    player_names=spec.get("player_names",[])
    player_role=spec.get("player_role","either")
    if player_names:
        if not isinstance(player_names,list) or len(player_names)>100: raise ValueError("Selecione até 100 jogadores.")
        if player_role not in ("white","black","either"): raise ValueError("Papel de jogador inválido.")
        pparts=[]
        for name in player_names:
            if not str(name).strip(): continue
            if player_role in ("white","either"):
                pparts.append("g.white = ?"); params.append(str(name))
            if player_role in ("black","either"):
                pparts.append("g.black = ?"); params.append(str(name))
        if pparts: parts.append("("+" OR ".join(pparts)+")")
    for item in conditions:
        if not isinstance(item, dict):
            raise ValueError("Condição inválida.")
        field, op, value = item.get("field"), item.get("op"), item.get("value")
        if field not in FIELDS or op not in OPERATORS or value in (None, ""):
            raise ValueError("Campo, operador ou valor inválido.")
        _, column, kind = FIELDS[field]
        if kind == "number":
            try: value = int(value)
            except (TypeError, ValueError): raise ValueError(f"O campo {field} exige um número.")
        sql_op, transform = OPERATORS[op]
        if op in ("contains", "starts") and kind != "text":
            raise ValueError("LIKE só pode ser usado em campos de texto.")
        parts.append(f"{column} {sql_op} ?")
        params.append(transform(value))
    clause = (" WHERE " + f" {logic} ".join(parts)) if parts else ""
    return "SELECT g.id, g.white, g.black, g.result, g.event, g.date, g.eco, g.white_elo, g.black_elo, g.ply_count FROM games g" + clause + " ORDER BY g.date DESC, g.id", params

def run_safe_sql(db, sql, limit=1000):
    sql = str(sql or "").strip()
    if not re.match(r"^(SELECT|WITH)\b", sql, re.I) or ";" in sql:
        raise ValueError("Somente uma consulta SELECT (ou WITH ... SELECT) é permitida; comandos múltiplos são bloqueados.")
    if len(sql) > 12000:
        raise ValueError("SQL excede 12.000 caracteres.")
    allowed = {"games"}
    def authorizer(action, arg1, arg2, dbname, source):
        if action == sqlite3.SQLITE_SELECT: return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ and arg1 in allowed: return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_FUNCTION and (arg2 or arg1 or "").lower() in {"count","min","max","avg","sum","lower","upper","length","coalesce","substr","trim","round"}: return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    limit = max(1, min(int(limit), 1000000))
    db.set_authorizer(authorizer)
    try:
        cur = db.execute(sql)
        names = [d[0] for d in (cur.description or [])]
        if "id" not in names:
            raise ValueError("A consulta precisa retornar a coluna id para identificar as partidas.")
        rows = cur.fetchmany(limit + 1)
        count_cursor = db.execute("SELECT count(*) FROM (" + sql + ")")
        total = count_cursor.fetchone()[0]
        count_cursor.close()
        cur.close()
        return {"columns": names, "games": [dict(zip(names, row)) for row in rows[:limit]], "total": total, "truncated": total > limit}
    finally:
        db.set_authorizer(None)

def create_experiment(db, name, spec, sql=None, params=None, seed=42):
    safe = "".join(c for c in str(name or "") if c.isalnum() or c in "-_ ").strip() or time.strftime("treinamento_%Y%m%d_%H%M%S")
    if sql:
        result = run_safe_sql(db, sql, limit=1000000)
        ids = []
        for row in result["games"]:
            try: ids.append(int(row["id"]))
            except (TypeError, ValueError, KeyError): continue
        if result["truncated"]: raise ValueError("A consulta excedeu o limite de um milhão de partidas.")
    else:
        query, bound = build_query(spec)
        id_cursor = db.execute(query, bound)
        ids = [r[0] for r in id_cursor.fetchall()]
        id_cursor.close()
    if not ids: raise ValueError("Nenhuma partida corresponde à consulta.")
    if len(ids) > 1000000: raise ValueError("O experimento excede um milhão de partidas.")
    # SQLite antigo limita variáveis por instrução (frequentemente 999).
    # Buscar em blocos mantém compatibilidade mesmo com acervos grandes.
    unique_ids = list(dict.fromkeys(ids))
    rows = []
    for start in range(0, len(unique_ids), 800):
        chunk = unique_ids[start:start + 800]
        placeholders = ",".join("?" for _ in chunk)
        chunk_cursor = db.execute(f"SELECT id, fingerprint, pgn FROM games WHERE id IN ({placeholders})", chunk)
        rows.extend(chunk_cursor.fetchall())
        chunk_cursor.close()
    rows = sorted(rows, key=lambda r: hashlib.sha256((str(seed) + r["fingerprint"]).encode()).hexdigest())
    total = len(rows)
    train_end = int(total * 0.8)
    valid_end = train_end + int(total * 0.1)
    splits = {"train": rows[:train_end], "validation": rows[train_end:valid_end], "test": rows[valid_end:]}
    out = Path("training_runs") / safe
    if out.exists():
        raise ValueError(f"Já existe um experimento chamado {safe}. Escolha outro nome para não sobrescrever seus arquivos.")
    out.mkdir(parents=True, exist_ok=False)
    digest = hashlib.sha256()
    for split, split_rows in splits.items():
        target = out / f"{split}.pgn"
        with target.open("w", encoding="utf-8", newline="\n") as dst:
            for row in split_rows:
                dst.write(row["pgn"] + "\n\n")
                digest.update(row["fingerprint"].encode())
    fingerprint = digest.hexdigest()
    query_text, query_params = (sql, params or []) if sql else build_query(spec)
    manifest = {
        "name": safe, "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "database": str(Path(db.execute("PRAGMA database_list").fetchone()[2]).resolve()),
        "source": "custom_sql" if sql else "visual_query_builder",
        "query": query_text, "parameters": query_params, "seed": seed,
        "total_games": total, "splits": {k: len(v) for k,v in splits.items()},
        "fingerprint": fingerprint,
        "files": {k: str((out / f"{k}.pgn").resolve()) for k in splits},
        "arena_note": "Use train.pgn para treino; validation.pgn para validação; test.pgn para avaliação final. O motor/pesos original não é alterado."
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "selection.sql").write_text(query_text + ("\n-- parâmetros: " + json.dumps(query_params, ensure_ascii=False) if query_params else "") + "\n", encoding="utf-8")
    experiment_cursor = db.cursor()
    experiment_cursor.execute("INSERT INTO experiments(name,filter_json,game_count,pgn_path,fingerprint) VALUES(?,?,?,?,?)",
               (safe, json.dumps({"spec":spec,"sql":sql,"seed":seed}, ensure_ascii=False), total, str((out/"train.pgn").resolve()), fingerprint))
    experiment_cursor.close()
    db.commit()
    return {"name":safe,"count":total,"splits":manifest["splits"],"directory":str(out.resolve()),"files":manifest["files"],"manifest":str((out/"manifest.json").resolve()),"fingerprint":fingerprint}
