#!/usr/bin/env python3
"""Export a locally generated train_packed.py pickle as safe JSON for the real NNUE viewer."""
import argparse, json, pickle
from pathlib import Path
import sunfish

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("network",help="pickle gerado localmente pelo train_packed.py")
    ap.add_argument("--output",default="neural_studio/trained-network.json")
    a=ap.parse_args()
    src=Path(a.network).resolve()
    if not src.is_file(): ap.error("Arquivo de rede não encontrado.")
    # Only open a pickle produced by your own local training run. Never open downloads from unknown sources.
    with src.open("rb") as f: d=pickle.load(f)
    required=("E","bias","v","N","segs","clampcp")
    missing=[k for k in required if k not in d]
    if missing: ap.error("Modelo não contém os campos esperados: "+", ".join(missing))
    payload={"format":"sunfish-nnue-float-v1","source":src.name,"N":int(d["N"]),
             "B":int(d.get("B",1)),"E":d["E"],"bias":d["bias"],"v":d["v"],
             "segs":list(d["segs"]),"clampcp":float(d["clampcp"]),
             "base_kind":d.get("base_kind","pst"),
             "pst":{p:[int(x) for x in sunfish.pst[p]] for p in "PNBRQK"}}
    out=Path(a.output).resolve(); out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(payload,separators=(",",":")),encoding="utf-8")
    print("Exportado:",out)
    print("Arquitetura: 768 ->",payload["N"],"-> 1 | parâmetros E:",sum(len(x) for x in payload["E"]))
    print("Este JSON contém pesos float reais da rede treinada; não é o arquivo compacto .sfnn.")
if __name__=="__main__": main()
