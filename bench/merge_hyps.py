"""Print <base> with every clip that also appears in <override> taken from <override> (both hyps.jsonl).

  python merge_hyps.py <base.hyps.jsonl> <override.hyps.jsonl> > merged.hyps.jsonl
"""

import json
import sys

rows = {}
for path in sys.argv[1:3]:
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        rows[r["id"]] = r
for r in rows.values():
    print(json.dumps(r, ensure_ascii=False))
