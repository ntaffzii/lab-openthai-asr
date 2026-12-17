#!/bin/sh
# Phase 3 (PLAN Rev 14): length ladder through the web, OpenThai no-cut break point, faster-whisper's own long-form.
# Run only when the machine is otherwise idle (the Whisper CER matrix must be finished): all jobs share the CPU.
# Default matrix ~21 h (Isan 120 min alone is ~7 h). Trim with env vars:
#   MODELS="typhoon-asr-edge" LENGTHS="15 60" sh run_phase3.sh
#   FULL="0.5 1 5" sh run_phase3.sh                     # OpenThai ladder lengths
# Add typhoon-api to MODELS to include the cloud model (public FLEURS audio only; needs TYPHOON_API_KEY).
# The no-cut part needs the engine-onnx piece cap raised first (recreates ONLY engine-onnx), from PowerShell:
#   $env:MAX_PIECE_S="7200"; docker compose up -d engine-onnx
# It is skipped with a warning while the cap is still 300 s. Rows already in results/phase3_length.json are skipped,
# so an interrupted run continues where it stopped. If other containers must keep running, label every row:
#   NOTE="other containers running" sh run_phase3.sh
set -e
W=http://web:8000
FULL=${FULL:-"0.5 1 5 15 30 60 120"}
LENGTHS=${LENGTHS:-"5 15 60 120"}
MODELS=${MODELS:-"typhoon-asr-edge typhoon-whisper-turbo typhoon-whisper-large-v3 typhoon-isan-whisper"}
NOTE=${NOTE:-}
for u in $W http://engine-onnx:8001 http://engine-nemo:8002 http://engine-whisper:8003; do
  until python -c "import urllib.request as u; u.urlopen('$u/health', timeout=3)" 2>/dev/null; do echo "waiting for $u"; sleep 5; done
done
echo "=== OpenThai ladder (web path, 28 s pieces)"
for m in $FULL; do python long_audio.py run "$m" openthai-edge --note "$NOTE"; done
echo "=== other models ladder (web path)"
for m in $LENGTHS; do python long_audio.py run "$m" $MODELS --note "$NOTE"; done
echo "=== faster-whisper own long-form, 5 min direct (compare with the web 5 min rows)"
for m in typhoon-whisper-turbo typhoon-whisper-large-v3 typhoon-isan-whisper; do
  python long_audio.py direct http://engine-whisper:8003 "$m" 5 --options '{"timestamps":true}' --note "$NOTE"
done
echo "=== OpenThai no-cut break point (direct, needs MAX_PIECE_S >= 7200)"
if python -c "import urllib.request as u, json, sys; sys.exit(0 if json.load(u.urlopen('http://engine-onnx:8001/health')).get('max_piece_s', 300) >= 7200 else 1)"; then
  for m in 5 10 12; do
    until python -c "import urllib.request as u; u.urlopen('http://engine-onnx:8001/health', timeout=3)" 2>/dev/null; do
      echo "waiting for engine-onnx (restart after OOM?)"; sleep 5
    done
    python long_audio.py direct http://engine-onnx:8001 openthai-edge "$m" --options '{"head":"tdt","timestamps":true}' --note "$NOTE"
  done
else
  echo "skipped: raise MAX_PIECE_S and recreate engine-onnx first (see header)"
fi
echo DONE
