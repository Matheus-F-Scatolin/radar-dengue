#!/bin/bash
# Final quiet-machine re-time of every working detector variant (RESULTS.md), one group at a time.
# Each group: baseline first (ratio reference), 6 mosaics x 5 repeats, interleaved round-robin.
cd "$(dirname "$0")/../.."   # the repo root
PY=.venv/bin/python
B="$PY -I scanner/speed/bench_detector.py --repeats 5"
L=scanner/speed/out/final
$B --tag final_g1_exact --variant baseline --variant torch_snapshot --variant torch_snapshot_direct --variant torch_direct --variant torch_shared > $L/g1.log 2>&1
$B --tag final_g2_fp16 --variant baseline --variant torch_fp16_predict --variant torch_fp16 --variant torch_fp16:batch=4 --variant torch_fp16:batch=16 --variant torch_fp16:batch=32 > $L/g2.log 2>&1
$B --tag final_g3_misc --variant baseline --variant torch_autocast --variant torch_bf16 --variant torch_channels_last > $L/g3.log 2>&1
$B --tag final_g5_tiling --variant baseline --variant tiling_circle --variant tiling_safe --variant tiling_overlap --variant tiling_combo > $L/g5.log 2>&1
$B --tag final_g6_export --variant baseline --variant export_coreml:artifact=coreml_float32_b8,units=cpu_and_gpu --variant export_coreml:artifact=coreml_float16_b1,units=cpu_and_gpu --variant export_coreml:artifact=coreml_float16_ane_b1,units=cpu_and_ne,threshold=0.39 > $L/g6.log 2>&1
$B --tag final_g4a_ts --variant baseline --variant torch_ts > $L/g4a.log 2>&1
$B --tag final_g4b_inductor --variant baseline --variant torch_inductor > $L/g4b.log 2>&1
echo done > $L/queue1.done
