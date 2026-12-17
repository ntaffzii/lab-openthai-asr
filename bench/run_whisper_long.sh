#!/bin/sh
# Whisper CER, second pass (PLAN Rev 15): without timestamps Whisper stops early on clips close to its 30 s window, so
# clips of at least 20 s are decoded again with timestamps on (the mode the web uses) and replace the first-pass text.
# Shorter clips keep the first pass. Run again after an interruption: finished clips are skipped.
set -e
R=/results/raw
until python -c "import urllib.request as u; u.urlopen('http://engine-whisper:8003/health', timeout=3)" 2>/dev/null; do sleep 5; done
run() { # <model id> <file prefix> <set> <dataset folder>
  M=/datasets/$4/manifest.jsonl
  B=$R/$2_int8_$3
  echo "=== $(date -u +%H:%M:%SZ) $2 on $3, clips >= 20 s"
  python decode_http.py http://engine-whisper:8003 $1 $M $B.long.hyps.jsonl --options '{"timestamps":true}' --min-s 20 > /tmp/speed.json
  if [ -s /tmp/speed.json ]; then tee $B.long.speed.json < /tmp/speed.json; fi
  python merge_hyps.py $B.hyps.jsonl $B.long.hyps.jsonl > $R/$2_int8ts20_$3.hyps.jsonl
  python score.py $R/$2_int8ts20_$3.hyps.jsonl $M --out $R/$2_int8ts20_$3.score.json
}
run typhoon-whisper-turbo    whisper_turbo    tvspeech tvspeech_test
run typhoon-whisper-large-v3 whisper_large_v3 fleurs   fleurs_th_test
run typhoon-whisper-turbo    whisper_turbo    fleurs   fleurs_th_test
run typhoon-whisper-turbo    whisper_turbo    isan     isan_test
run typhoon-isan-whisper     whisper_isan     isan     isan_test
echo "=== $(date -u +%H:%M:%SZ) DONE"
