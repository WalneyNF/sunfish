from chess_archive.archive import ChessArchive
def test_all_games_and_duplicate(tmp_path):
 p=tmp_path/"multi.pgn"; p.write_text('[Event "A"]\n[White "W"]\n[Black "B"]\n[Result "1-0"]\n\n1. e4 e5 1-0\n\n[Event "C"]\n[White "X"]\n[Black "Y"]\n[Result "0-1"]\n\n1. d4 d5 0-1\n',encoding="utf-8")
 with ChessArchive(tmp_path/"db.sqlite3") as db:
  a=db.import_path(p); assert (a["read"],a["added"],a["duplicates"])==(2,2,0)
  b=db.import_path(p); assert (b["read"],b["added"],b["duplicates"])==(2,0,2)
  assert db.stats()["games"]==2

def test_import_directory_and_zip(tmp_path):
 import zipfile
 folder=tmp_path/"pgns"; folder.mkdir()
 one='[Event "One"]\n[White "A"]\n[Black "B"]\n[Result "1-0"]\n\n1. e4 e5 1-0\n'
 two='[Event "Two"]\n[White "C"]\n[Black "D"]\n[Result "0-1"]\n\n1. d4 d5 0-1\n'
 (folder/"a.pgn").write_text(one,encoding="utf-8")
 (folder/"b.pgn").write_text(two,encoding="utf-8")
 with ChessArchive(tmp_path/"library.sqlite3") as db:
  result=db.import_path(folder)
  assert result["files"]==2 and result["read"]==2 and result["added"]==2
  archive=tmp_path/"more.zip"
  with zipfile.ZipFile(archive,"w") as z:
   z.writestr("nested/c.pgn",one)
   z.writestr("nested/d.pgn",two)
  result=db.import_path(archive)
  assert result["files"]==2 and result["read"]==2 and result["added"]==0 and result["duplicates"]==2
  assert db.stats()["games"]==2

def test_directory_imports_pgns_inside_multiple_zip_files(tmp_path):
 import zipfile
 root=tmp_path/"pgns_zip"
 root.mkdir()
 pgn_a='[Event "Zip A"]\n[White "Player A"]\n[Black "Player B"]\n[Result "1-0"]\n\n1. e4 e5 1-0\n'
 pgn_b='[Event "Zip B"]\n[White "Player C"]\n[Black "Player D"]\n[Result "0-1"]\n\n1. d4 d5 0-1\n'
 with zipfile.ZipFile(root/"partidas_1.zip","w") as z:
  z.writestr("lote/a.pgn",pgn_a)
 with zipfile.ZipFile(root/"partidas_2.zip","w") as z:
  z.writestr("lote/b.pgn",pgn_b)
 with ChessArchive(tmp_path/"library.sqlite3") as db:
  result=db.import_path(root)
  assert result["files"]==2
  assert result["read"]==2
  assert result["added"]==2
  assert result["duplicates"]==0
  assert db.stats()["games"]==2
  found=db.search({"player":"Player"},limit=10)
  assert found["total"]==2
