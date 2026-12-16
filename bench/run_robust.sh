#!/bin/sh
# Robustness: OpenThai (ONNX TDT) and Typhoon ASR Edge (NeMo TDT) on 300 perturbed FLEURS clips per condition.
set -e
R=/results/raw/robust
mkdir -p $R
python perturb.py --n 300 --seed 0
for u in http://engine-onnx:8001 http://engine-nemo:8002; do
  until python -c "import urllib.request as u; u.urlopen('$u/health', timeout=3)" 2>/dev/null; do echo "waiting for $u"; sleep 5; done
done
for c in clean white_snr20 white_snr10 white_snr5 babble_snr10 phone_8k volume_minus20db; do
  M=/datasets/fleurs_robust/$c/manifest.jsonl
  python decode_http.py http://engine-onnx:8001 openthai-edge $M $R/openthai_$c.hyps.jsonl --options '{"head":"tdt"}' > /dev/null
  python decode_http.py http://engine-nemo:8002 typhoon-asr-edge $M $R/typhoon_$c.hyps.jsonl --options '{"head":"tdt","timestamps":false}' > /dev/null
  echo "== $c"
  python paired.py $R/typhoon_$c.hyps.jsonl $R/openthai_$c.hyps.jsonl $M | tee $R/paired_$c.json
done
echo DONE
