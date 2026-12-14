import argparse,json
from .archive import ChessArchive
def main():
 p=argparse.ArgumentParser(description="Importa todos os PGNs para SQLite."); p.add_argument("path"); p.add_argument("--db",default="chess_archive/library.sqlite3"); a=p.parse_args()
 with ChessArchive(a.db) as db:
  result=db.import_path(a.path); print(json.dumps(result,ensure_ascii=False,indent=2)); print("TOTAL NO BANCO:",db.stats()["games"])
if __name__=="__main__": main()
