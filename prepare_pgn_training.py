#!/usr/bin/env python3
"""Convert selected PGN games into Stockfish-labelled JSONL.zst for train_packed.py."""
from __future__ import annotations
import argparse, hashlib, json, shutil, subprocess, sys, tempfile, time

try:
    import zstandard as zstd
except ImportError:
    zstd = None
from pathlib import Path

try:
    import chess
    import chess.pgn
    import chess.engine
except ImportError:
    raise SystemExit("Dependência ausente: python -m pip install chess==1.9.4")

def main():
    ap=argparse.ArgumentParser(description="Extrai posições de PGNs e rotula com avaliações Stockfish.")
    ap.add_argument("--pgn",required=True,help="Arquivo PGN ou pasta com PGNs")
    ap.add_argument("--stockfish",required=True,help="Caminho completo do stockfish.exe")
    ap.add_argument("--out",default="training_data/pgn_stockfish.jsonl.zst")
    ap.add_argument("--depth",type=int,default=10)
    ap.add_argument("--max-positions",type=int,default=0)
    ap.add_argument("--every-plies",type=int,default=2,help="Avalia uma posição a cada N meios-lances")
    ap.add_argument("--min-ply",type=int,default=8)
    ap.add_argument("--threads",type=int,default=2)
    ap.add_argument("--hash",type=int,default=256)
    ap.add_argument("--skip-duplicates",action="store_true",default=True)
    args=ap.parse_args()
    source=Path(args.pgn).expanduser().resolve()
    engine_path=Path(args.stockfish).expanduser().resolve()
    if not source.exists(): ap.error(f"PGN não encontrado: {source}")
    if not engine_path.is_file(): ap.error(f"Stockfish não encontrado: {engine_path}")
    if args.depth<1 or args.every_plies<1 or args.max_positions<0: ap.error("depth e every-plies devem ser positivos; max-positions deve ser zero (ilimitado) ou positivo")
    files=[source] if source.is_file() else sorted(p for p in source.rglob("*") if p.is_file() and p.suffix.lower()==".pgn")
    if not files: ap.error("Nenhum arquivo .pgn encontrado.")
    out=Path(args.out).resolve(); out.parent.mkdir(parents=True,exist_ok=True)
    zstd_exe=shutil.which("zstd")
    if zstd is None and not zstd_exe:
        ap.error("Dependência ausente: python -m pip install zstandard (ou instale o Zstandard CLI).")
    total_games=unique_games=duplicate_games=total_positions=skipped=0; seen=set(); seen_games=set(); started=time.time()
    def under_limit(): return args.max_positions == 0 or total_positions < args.max_positions
    limit_label = f"{args.max_positions:,}" if args.max_positions else "ilimitado"
    print(f"PGNs: {len(files)} arquivo(s) | Stockfish depth {args.depth}",flush=True)
    with tempfile.NamedTemporaryFile("w",encoding="utf-8",suffix=".jsonl",delete=False) as tmp:
        raw=Path(tmp.name)
        tmp.close()  # Windows: release the handle before reopening and unlinking the file.
        try:
            with chess.engine.SimpleEngine.popen_uci(str(engine_path)) as engine:
                engine.configure({"Threads":args.threads,"Hash":args.hash})
                with raw.open("w",encoding="utf-8") as dst:
                    for file_index,path in enumerate(files,1):
                        print(f"[{file_index}/{len(files)}] Lendo {path}",flush=True)
                        with path.open("r",encoding="utf-8-sig",errors="replace") as src:
                            while under_limit():
                                game=chess.pgn.read_game(src)
                                if game is None: break
                                total_games+=1
                                if game.errors:
                                    skipped+=1
                                    print(f"  PGN com erro ignorado: {game.errors[0]}",flush=True)
                                    continue
                                board=game.board()
                                moves_uci=[move.uci() for move in game.mainline_moves()]
                                identity=game.headers.get("FEN","startpos")+"|"+ " ".join(moves_uci)
                                digest=hashlib.sha256(identity.encode("utf-8")).hexdigest()
                                if digest in seen_games:
                                    duplicate_games+=1
                                    if duplicate_games%100==1:
                                        print(f"  Partidas repetidas ignoradas: {duplicate_games:,}",flush=True)
                                    continue
                                seen_games.add(digest)
                                unique_games+=1
                                for ply,move in enumerate(game.mainline_moves(),start=1):
                                    if ply>=args.min_ply and (ply-args.min_ply)%args.every_plies==0:
                                        fen=board.fen()
                                        sample_key = fen + "|" + move.uci()
                                        if not args.skip_duplicates or sample_key not in seen:
                                            try:
                                                info=engine.analyse(board,chess.engine.Limit(depth=args.depth))
                                                score=info["score"].white().score(mate_score=10000)
                                                pv=info.get("pv",[])
                                                if score is not None and pv:
                                                    row={"fen":fen,"played_move":move.uci(),"ply":ply,"game_result":game.headers.get("Result","*"),"evals":[{"depth":info.get("depth",args.depth),"pvs":[{"cp":int(score),"line":" ".join(m.uci() for m in pv)}]}]}
                                                    dst.write(json.dumps(row,separators=(",",":"))+"\n")
                                                    total_positions+=1
                                                    if args.skip_duplicates: seen.add(sample_key)
                                                    if total_positions%25==0:
                                                        elapsed=max(time.time()-started,.001)
                                                        print(f"  Posições avaliadas: {total_positions:,}/{limit_label} | {total_positions/elapsed:.1f}/s | partidas: {total_games}",flush=True)
                                            except (chess.engine.EngineError, chess.engine.EngineTerminatedError) as exc:
                                                print(f"  Falha ao avaliar posição: {exc}",flush=True)
                                                raise
                                    board.push(move)
                                    if not under_limit(): break
                                if not under_limit(): break
                        if not under_limit(): break
            if total_positions==0: raise SystemExit("Nenhuma posição válida foi avaliada. Verifique PGN, Stockfish e limites.")
            print(f"Compactando {total_positions:,} posições...",flush=True)
            if zstd is not None:
                compressor = zstd.ZstdCompressor(level=3)
                with raw.open("rb") as src, out.open("wb") as dst:
                    with compressor.stream_writer(dst, closefd=False) as writer:
                        shutil.copyfileobj(src, writer, length=1024 * 1024)
            else:
                subprocess.run([zstd_exe,"-q","-f","-T0","-3",str(raw),"-o",str(out)],check=True)
            print(f"Concluído: {out}",flush=True)
            print(f"Partidas lidas: {total_games:,} | partidas únicas: {unique_games:,} | duplicadas ignoradas: {duplicate_games:,} | posições únicas avaliadas: {total_positions:,} | erros PGN: {skipped}",flush=True)
            print(f"Tempo: {(time.time()-started)/60:.1f} min | arquivo: {out.stat().st_size/1024/1024:.2f} MB",flush=True)
        finally:
            raw.unlink(missing_ok=True)

if __name__=="__main__": main()
