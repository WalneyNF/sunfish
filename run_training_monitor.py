#!/usr/bin/env python3
"""Run train_packed.py while streaming progress and writing monitor telemetry."""
import argparse, json, os, re, subprocess, sys, time, statistics, pickle
from pathlib import Path

PATTERN = re.compile(r"epoch\s+(\d+):\s+train\s+([0-9.eE+-]+)\s+val\s+([0-9.eE+-]+)\s+val-MAE\s+([0-9.eE+-]+)\s+cp\s+clip-saturated\s+([0-9.eE+-]+)%")
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--telemetry-dir",required=True)
    ap.add_argument("--log",required=True)
    ap.add_argument("trainer_args",nargs=argparse.REMAINDER)
    a=ap.parse_args()
    args=a.trainer_args
    if args and args[0]=="--": args=args[1:]
    if not args: ap.error("Informe os argumentos do train_packed.py após --")
    root=Path(__file__).resolve().parent
    cmd=[sys.executable,str(root/"nnue_4k"/"packed"/"train_packed.py"),*args]
    out=Path(a.telemetry_dir).resolve(); out.mkdir(parents=True,exist_ok=True)
    log=Path(a.log).resolve(); log.parent.mkdir(parents=True,exist_ok=True)
    epochs=[]; best_epoch=None; best=float("inf"); start=time.time()
    with log.open("w",encoding="utf-8") as lf:
        proc=subprocess.Popen(cmd,cwd=str(root),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",bufsize=1)
        for line in proc.stdout:
            print(line,end="",flush=True); lf.write(line); lf.flush()
            m=PATTERN.search(line)
            if m:
                row={"epoch":int(m.group(1)),"train":float(m.group(2)),"val":float(m.group(3)),"val_mae_cp":float(m.group(4)),"clip_saturated_pct":float(m.group(5))}
                epochs.append(row)
                if row["val"]<best: best=row["val"]; best_epoch=row["epoch"]
                payload={"experiment":out.parent.name,"architecture":"768 -> N -> 1","epochs":epochs,"best_epoch":best_epoch,"log_file":str(log),"elapsed_seconds":time.time()-start}
                tmp=out/"metrics.json.tmp"; tmp.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8"); tmp.replace(out/"metrics.json")
        code=proc.wait()
    if code: raise SystemExit(code)
    # Validate the final SFNN with the actual engine loader before reporting success.
    packed_network = None
    for i, arg in enumerate(args[:-1]):
        if arg == "--out":
            packed_network = Path(args[i + 1]).resolve()
            break
    if packed_network and packed_network.suffix.lower() == ".sfnn":
        if not packed_network.is_file():
            raise SystemExit("Treinamento terminou sem criar a rede SFNN: " + str(packed_network))
        verify = root / "nnue_4k" / "packed" / "verify.py"
        engine = root / "nnue_4k" / "sunfish_nnue.py"
        print("Validando a rede com o carregador real do motor...", flush=True)
        check = subprocess.run(
            [sys.executable, str(verify), str(engine), str(packed_network), "30", "3"],
            cwd=str(root), text=True, encoding="utf-8", errors="replace"
        )
        if check.returncode:
            raise SystemExit("A rede foi gerada, mas falhou na validação do motor.")
        print("Validação SFNN concluída.", flush=True)
    # Snapshot statistics from the trainer's float inspection export.
    network=None
    for i,arg in enumerate(args[:-1]):
        if arg=="--float-out": network=Path(args[i+1])
    snapshot=None
    if network and network.exists():
        with network.open("rb") as f: model=pickle.load(f)
        weights=model.get("E") if isinstance(model,dict) else None
        if weights:
            flat=[float(v) for row in weights for v in row]
            stride=max(1,len(flat)//512)
            sample=flat[::stride][:512]
            snapshot={"min":min(flat),"max":max(flat),"mean":statistics.fmean(flat),"std":statistics.pstdev(flat),"sample":sample}
    payload={"experiment":out.parent.name,"architecture":"768 -> N -> 1","epochs":epochs,"best_epoch":best_epoch,"network":str(network) if network else None,"weight_snapshot":snapshot,"elapsed_seconds":time.time()-start}
    (out/"metrics.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    print("Telemetria salva em:",out/"metrics.json",flush=True)
if __name__=="__main__": main()
