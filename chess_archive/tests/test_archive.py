from chess_archive.archive import ChessArchive
def test_all_games_and_duplicate(tmp_path):
 p=tmp_path/"multi.pgn"; p.write_text('[Event "A"]\n[White "W"]\n[Black "B"]\n[Result "1-0"]\n\n1. e4 e5 1-0\n\n[Event "C"]\n[White "X"]\n[Black "Y"]\n[Result "0-1"]\n\n1. d4 d5 0-1\n',encoding="utf-8")
 with ChessArchive(tmp_path/"db.sqlite3") as db:
  a=db.import_path(p); assert (a["read"],a["added"],a["duplicates"])==(2,2,0)
  b=db.import_path(p); assert (b["read"],b["added"],b["duplicates"])==(2,0,2)
  assert db.stats()["games"]==2
