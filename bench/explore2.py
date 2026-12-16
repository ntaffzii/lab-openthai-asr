import json, re, sys, numpy as np, score
HYPS, MAN = sys.argv[1], sys.argv[2]
man = {json.loads(l)["id"]: json.loads(l) for l in open(MAN, encoding="utf-8")}
hyp = {json.loads(l)["id"]: json.loads(l)["pred_text"] for l in open(HYPS, encoding="utf-8")}
rows = []
for i in hyp:
    r, h = score.spoken(man[i]["text"]), score.spoken(hyp[i])
    s, d, ins = score.edits(r, h)
    rows.append((i, len(r), s + d + ins, len(h), bool(re.search(r"\d", man[i]["text"])), bool(re.search(r"[A-Za-z]", man[i]["text"]))))
n = np.array([x[1] for x in rows]); e = np.array([x[2] for x in rows]); L = np.array([x[3] for x in rows])
dig = np.array([x[4] for x in rows]); lat = np.array([x[5] for x in rows])
dbl = L > 1.5 * n
print("total CER", e.sum() / n.sum() * 100)
for name, m in [("digit refs", dig), ("latin refs", lat), ("hyp > 1.5x ref (doubled)", dbl), ("rest", ~(dig | lat | dbl))]:
    print(f"{name:28s} clips {m.sum():4d} refchars {n[m].sum():6d} edits {e[m].sum():5d}  CER {e[m].sum()/max(n[m].sum(),1)*100:5.2f}  share of all edits {e[m].sum()/e.sum()*100:4.1f}%")
cap = np.minimum(e, n)
print("CER if per-clip edits capped at ref length:", cap.sum() / n.sum() * 100)
print("CER excluding doubled clips:", e[~dbl].sum() / n[~dbl].sum() * 100)
