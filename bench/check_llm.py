"""Check the LLM alone: 20 correct sentences in, compare with the expected answers."""
import json
import time
from datetime import datetime
from pathlib import Path

from extract import LLM_MODEL, PAUSE, PROMPT_VERSION, call_llm

TRIES = 3


def ask(text: str, tag: str):
    """Return the extracted fields, or None if the LLM never answered."""
    for attempt in range(1, TRIES + 1):
        time.sleep(PAUSE * attempt)  # wait longer after each failure
        try:
            return call_llm(content=text).parsed.model_dump()
        except Exception as e:
            print(f"{tag} | try {attempt} failed: {str(e)[:80]}")
    return None


if __name__ == '__main__':

    root = Path(__file__).resolve().parent.parent
    path = root / "bench" / "static" / "llm_check.json"
    data = json.loads(path.read_text(encoding="utf-8"))

    correct = {"dialect": 0, "fusha": 0}
    failed = []   # no answer: not counted as a wrong answer
    results = []

    for item in data:
        tag = f"{item['id']} {item['style']}"
        response = ask(item['text'], tag)

        if response is None:
            failed.append(tag)
            continue

        # Map each wrong field to (what the LLM said, what we expected)
        expected = item['expected']
        diffs = {k: (response[k], expected[k]) for k in expected if response[k] != expected[k]}

        if not diffs:
            correct[item['style']] += 1
            print(f"{tag} | OK")
        else:
            print(f"{tag} | {diffs}")

        results.append({**item, "extracted": response, "ok": not diffs})

    print(correct, "| no answer:", failed)

    out = root / "results" / "llm_check.json"
    report = {
        "llm_model": LLM_MODEL,
        "prompt_version": PROMPT_VERSION,
        "date": datetime.now().isoformat(timespec="seconds"),
        "correct": correct,
        "no_answer": failed,
        "results": results,
    }
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
