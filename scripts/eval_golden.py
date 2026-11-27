"""Jalankan golden set terhadap API yang hidup, tulis docs/EVAL.md.

Contoh:
    python3 scripts/eval_golden.py                 # chat + tools
    python3 scripts/eval_golden.py --modes chat tools research
    BASE=http://localhost:5000 python3 scripts/eval_golden.py
"""
import argparse
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden" / "golden.json"
OUT = ROOT / "docs" / "EVAL.md"
BASE = "http://localhost:5000/api"


def post(path, payload, timeout=660):
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return json.loads(res.read()), int((time.time() - started) * 1000), None
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")[:200]
        return None, int((time.time() - started) * 1000), f"HTTP {exc.code}: {body}"
    except Exception as exc:
        return None, int((time.time() - started) * 1000), str(exc)[:200]


def text_of(mode, body):
    if not body:
        return ""
    return body.get("article") if mode == "research" else body.get("reply", "")


def check(mode, case, body, latency, error):
    if error:
        return False, f"error: {error}", ""
    text = text_of(mode, body)
    low = text.lower()
    reasons = []
    if len(text) < case.get("min_chars", 1):
        reasons.append(f"panjang {len(text)} < {case.get('min_chars')}")
    for word in case.get("all", []):
        if word.lower() not in low:
            reasons.append(f"tidak memuat '{word}'")
    if case.get("any"):
        if not any(word.lower() in low for word in case["any"]):
            reasons.append(f"tidak memuat salah satu {case['any']}")
    meta = (body or {}).get("meta", {})
    return not reasons, "; ".join(reasons) or "ok", meta


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--modes", nargs="+", default=["chat", "tools"])
    args = parser.parse_args()
    golden = json.loads(GOLDEN.read_text())

    rows, passed, total = [], 0, 0
    for mode in args.modes:
        for case in golden.get(mode, []):
            total += 1
            if mode == "research":
                body, latency, error = post("/research", {"topic": case["prompt"]})
            else:
                body, latency, error = post(f"/{mode}", {"message": case["prompt"]})
            ok, reason, meta = check(mode, case, body, latency, error)
            passed += ok
            rows.append((mode, case["id"], ok, latency, meta, reason))
            print(f"{'PASS' if ok else 'FAIL'} {case['id']} {latency}ms {reason}")

    lines = [
        "# EVAL — hasil golden set",
        "",
        f"Tanggal: {time.strftime('%Y-%m-%d %H:%M')} · Mode: {', '.join(args.modes)}",
        f"Hasil otomatis: **{passed}/{total}** lolos",
        "",
        "| Mode | ID | Hasil | Latensi | Prompt ver | Token in | Token out | Catatan |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for mode, cid, ok, latency, meta, reason in rows:
        lines.append(
            f"| {mode} | {cid} | {'PASS' if ok else 'FAIL'} | {latency} ms | "
            f"{meta.get('prompt_version', '-')} | {meta.get('tokens_in', '-')} | "
            f"{meta.get('tokens_out', '-')} | {reason} |"
        )
    lines += [
        "",
        "## Rubrik manual (isi 1–5)",
        "",
        "| ID | Akurasi | Relevansi | Format | Rata-rata |",
        "|---|---|---|---|---|",
        *[f"| {cid} | | | | |" for _, cid, *_ in rows],
        "",
        "Ambang lulus: rata-rata ≥ 4 dan penolakan benar 100% (baris *refusal*).",
        "",
        "Catatan: penilaian otomatis hanya memeriksa isi wajib dan panjang. Skor rubrik tetap manual.",
    ]
    OUT.write_text("\n".join(lines) + "\n")
    print(f"\n{passed}/{total} lolos · ditulis ke {OUT.relative_to(ROOT)}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
