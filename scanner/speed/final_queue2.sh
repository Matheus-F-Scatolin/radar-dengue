#!/bin/bash
# Stacked variants (RESULTS.md): timing at 500 m and 580 m, then accuracy, one process at a time.
cd "$(dirname "$0")/../.."   # the repo root
PY=.venv/bin/python
L=scanner/speed/out/final
V="--variant baseline --variant torch_fp16_predict --variant best_exact --variant best_safe --variant best_tradeoff"
$PY -I scanner/speed/bench_detector.py --repeats 5 --tag final_g7_stacks500 $V > $L/g7_500.log 2>&1
$PY -I scanner/speed/bench_detector.py --repeats 5 --tag final_g7_stacks580 --mosaics scanner/speed/out/mosaics580 $V > $L/g7_580.log 2>&1
for v in best_safe best_exact best_tradeoff torch_fp16_predict torch_fp16 tiling_circle torch_snapshot_direct; do
  $PY -I scanner/speed/accuracy.py --variant $v --out scanner/speed/out/final/acc_$v.json > $L/acc_$v.log 2>&1
done
for v in best_safe best_exact best_tradeoff tiling_circle; do
  $PY -I scanner/speed/accuracy580.py --variant $v --skip-ufmg --out scanner/speed/out/final/acc580_$v.json > $L/acc580_$v.log 2>&1
done
$PY -I scanner/speed/ufmg_full.py --variant best_safe --variant best_tradeoff --variant torch_fp16 > $L/ufmg_full.log 2>&1
echo done > $L/queue2.done
