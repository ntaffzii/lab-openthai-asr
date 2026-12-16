#!/bin/sh
# Phase 2, small models: OpenThai (ONNX TDT) and Typhoon ASR Edge (NeMo TDT) on TVSpeech and Isan test,
# plus iApp's published hypotheses on the same sets through our scorer.
set -e
R=/results/raw
IAPP=$(echo /cache/hub/models--iapp--OpenThai2.1-ASR-Edge-20261205/snapshots/*/benchmark/hyps)
for u in http://engine-onnx:8001 http://engine-nemo:8002; do
  until python -c "import urllib.request as u; u.urlopen('$u/health', timeout=3)" 2>/dev/null; do echo "waiting for $u"; sleep 5; done
done
for pair in "tvspeech tvspeech_test tv" "isan isan_test isan"; do
  set -- $pair
  M=/datasets/$2/manifest.jsonl
  echo "=== iApp published hyps on $1"
  python score.py $IAPP/$3.jsonl $M --out $R/iapp_published_$1.score.json
  echo "=== openthai_onnx_tdt_fp32_$1"
  python decode_http.py http://engine-onnx:8001 openthai-edge $M $R/openthai_onnx_tdt_fp32_$1.hyps.jsonl --options '{"head":"tdt"}' | tee $R/openthai_onnx_tdt_fp32_$1.speed.json
  python score.py $R/openthai_onnx_tdt_fp32_$1.hyps.jsonl $M --out $R/openthai_onnx_tdt_fp32_$1.score.json
  python compare_hyps.py $R/openthai_onnx_tdt_fp32_$1.hyps.jsonl $IAPP/$3.jsonl --show 0
  echo "=== typhoon_asr_edge_tdt_$1"
  python decode_http.py http://engine-nemo:8002 typhoon-asr-edge $M $R/typhoon_asr_edge_tdt_$1.hyps.jsonl --options '{"head":"tdt","timestamps":false}' | tee $R/typhoon_asr_edge_tdt_$1.speed.json
  python score.py $R/typhoon_asr_edge_tdt_$1.hyps.jsonl $M --out $R/typhoon_asr_edge_tdt_$1.score.json
  echo "=== paired: Typhoon Edge minus OpenThai on $1"
  python paired.py $R/typhoon_asr_edge_tdt_$1.hyps.jsonl $R/openthai_onnx_tdt_fp32_$1.hyps.jsonl $M
done
echo "=== Typhoon's published TVSpeech hyps (format check)"
head -c 300 /cache/hub/models--typhoon-ai--typhoon-asr-edge/snapshots/*/eval/tvspeech.tdt_greedy.jsonl; echo
echo DONE
