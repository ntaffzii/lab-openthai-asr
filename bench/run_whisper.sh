#!/bin/sh
# Whisper CER: int8 on CPU, greedy, no timestamps. Cheapest first, so stopping early still leaves whole sets.
# Run again after an interruption: finished clips are skipped.
set -e
R=/results/raw
until python -c "import urllib.request as u; u.urlopen('http://engine-whisper:8003/health', timeout=3)" 2>/dev/null; do sleep 5; done
run() { # <model id> <file prefix> <set> <dataset folder>
  M=/datasets/$4/manifest.jsonl
  O=$R/$2_int8_$3
  echo "=== $(date -u +%H:%M:%SZ) $2 on $3"
  python decode_http.py http://engine-whisper:8003 $1 $M $O.hyps.jsonl > /tmp/speed.json
  if [ -s /tmp/speed.json ]; then tee $O.speed.json < /tmp/speed.json; fi
  python score.py $O.hyps.jsonl $M --out $O.score.json
}
run typhoon-whisper-turbo    whisper_turbo    fleurs   fleurs_th_test
run typhoon-whisper-turbo    whisper_turbo    tvspeech tvspeech_test
run typhoon-whisper-turbo    whisper_turbo    isan     isan_test
run typhoon-isan-whisper     whisper_isan     isan     isan_test
run typhoon-whisper-large-v3 whisper_large_v3 fleurs   fleurs_th_test
echo "=== $(date -u +%H:%M:%SZ) DONE"
