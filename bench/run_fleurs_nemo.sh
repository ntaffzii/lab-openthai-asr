#!/bin/sh
# Phase 1 run: NeMo engine (OpenThai .nemo and Typhoon ASR Edge) on the full FLEURS Thai test set, TDT head, no timestamps.
set -e
B=http://engine-nemo:8002
M=/datasets/fleurs_th_test/manifest.jsonl
R=/results/raw
IAPP=$(echo /cache/hub/models--iapp--OpenThai2.1-ASR-Edge-20261205/snapshots/*/benchmark/hyps/fleurs.jsonl)
until python -c "import urllib.request as u; u.urlopen('$B/health', timeout=3)" 2>/dev/null; do echo waiting for engine; sleep 5; done
for m in openthai-edge-nemo typhoon-asr-edge; do
  name="$(echo $m | tr - _)_tdt_fleurs"
  echo "=== $name"
  python decode_http.py $B $m $M $R/$name.hyps.jsonl --options '{"head":"tdt","timestamps":false}' | tee $R/$name.speed.json
  python score.py $R/$name.hyps.jsonl $M --out $R/$name.score.json
  [ $m = openthai-edge-nemo ] && python compare_hyps.py $R/$name.hyps.jsonl $IAPP --show 2
  [ $m = openthai-edge-nemo ] && python compare_hyps.py $R/$name.hyps.jsonl $R/openthai_onnx_tdt_fp32_fleurs.hyps.jsonl --show 0
done
echo DONE
