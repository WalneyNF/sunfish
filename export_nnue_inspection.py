#!/usr/bin/env python3
"""Export diagnostic lane contributions from a trusted Sunfish .sfnn file.

The values are packed NNUE accumulator deltas, NOT the original float E matrix.
Only .sfnn is accepted; pickle files are intentionally rejected because pickle
loading can execute arbitrary code.
"""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKED = HERE.parent / "nnue_4k" / "packed"
sys.path.insert(0, str(PACKED))
import pnet

PIECES = "PNBRQKpnbrqk"
SQUARES = [(r, f) for r in range(8) for f in range(8)]
SQUARE120 = [r * 10 + f for r in range(2, 10) for f in range(1, 9)]

def signed_lanes(value: int, count: int):
    vals = pnet.unpacklanes(value, count)
    return [v - 65536 if v >= 32768 else v for v in vals]

def main():
    ap = argparse.ArgumentParser(description="Inspeciona contribuições compactadas de uma rede Sunfish NNUE.")
    ap.add_argument("network", help="Arquivo .sfnn confiável")
    ap.add_argument("--output", default="neural_studio/nnue-inspection.json")
    ap.add_argument("--bucket-pair", type=int, default=0,
                    help="Par de buckets absoluto para redes B>1 (0 até B*B-1)")
    args = ap.parse_args()
    src = Path(args.network).resolve()
    if src.suffix.lower() != ".sfnn":
        ap.error("Por segurança, esta ferramenta aceita somente .sfnn. Não carregue pickle de origem desconhecida.")
    net = pnet.load(str(src))
    N, B = net.N, net.B
    if not 0 <= args.bucket_pair < B * B:
        ap.error(f"--bucket-pair deve estar entre 0 e {B*B-1}")
    if B == 1:
        rows = net.rows[0]
    else:
        rows = net.rows_kb[0][args.bucket_pair]
    count = net.lanes
    pieces = []
    all_values = []
    for piece in PIECES:
        squares = []
        for r in range(8):
            for f in range(8):
                s120 = (r + 2) * 10 + (f + 1)
                lanes = signed_lanes(rows[piece][s120], count)
                squares.append({"square": chr(97+f)+str(8-r), "lanes": lanes})
                all_values.extend(lanes)
        pieces.append({"piece": piece, "squares": squares})
    meta = {
        "format": "sunfish-packed-lane-inspection-v1",
        "source": src.name, "N": N, "B": B, "lanes": count,
        "bucket_pair": args.bucket_pair, "shift": net.shift,
        "clampcp": net.clampcp, "segments": list(net.segs),
        "extension": net.ext,
        "warning": "Valores são deltas de acumulador quantizados/empacotados por característica, não pesos float originais da matriz E."
    }
    vals = sorted(all_values)
    meta["statistics"] = {
        "count": len(vals), "min": vals[0] if vals else 0,
        "max": vals[-1] if vals else 0,
        "mean": sum(vals)/len(vals) if vals else 0,
        "nonzero": sum(v != 0 for v in vals)
    }
    out = Path(args.output).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"meta": meta, "pieces": pieces}, separators=(",", ":")), encoding="utf-8")
    print(f"Rede: {src.name}")
    print(f"Arquitetura: 768 -> {N} -> 1 | buckets: {B} | lanes empacotadas: {count}")
    print(f"Inspeção salva: {out}")
    print("Nota: a visualização mostra contribuições compactadas, não os pesos float originais.")

if __name__ == "__main__":
    main()
