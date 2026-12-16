#!/bin/sh
# Phase 1 run: OpenThai (engine-onnx) on the full FLEURS Thai test set, scored and compared with iApp's published hyps.
set -e
B=http://engine-onnx:8001
M=/datasets/fleurs_th_test/manifest.jsonl
R=/results/raw
IAPP=$(echo /cache/hub/models--iapp--OpenThai2.1-ASR-Edge-20261205/snapshots/*/benchmark/hyps/fleurs.jsonl)
mkdir -p $R
for cfg in 'tdt false' 'ctc false' 'tdt true'; do
  set -- $cfg
  name="openthai_onnx_$1_$([ $2 = true ] && echo int8 || echo fp32)_fleurs"
  echo "=== $name"
  python decode_http.py $B openthai-edge $M $R/$name.hyps.jsonl --options "{\"head\":\"$1\",\"int8\":$2}" | tee $R/$name.speed.json
  python score.py $R/$name.hyps.jsonl $M --out $R/$name.score.json
  python compare_hyps.py $R/$name.hyps.jsonl $IAPP --show 3
done
echo "=== iApp published hyps, our scorer"
python score.py $IAPP $M --out $R/iapp_published_fleurs.score.json
echo DONE
