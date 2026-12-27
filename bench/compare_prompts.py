"""Run the old and the new prompt on the same test sentences, 3 times each."""
import json
import sys
from pathlib import Path

import extract
from check_llm import ask
from static import extractor_prompt, extractor_prompt_v2

RUNS = 3
PROMPTS = {'v1': extractor_prompt.SYSTEM_PROMPT, 'v2': extractor_prompt_v2.SYSTEM_PROMPT}


if __name__ == '__main__':

    root = Path(__file__).resolve().parent.parent
    path = root / "bench" / "static" / "llm_check_v2.json"
    sentences = json.loads(path.read_text(encoding="utf-8"))

    # "python bench/compare_prompts.py v1" runs only the old prompt
    versions = sys.argv[1:] or list(PROMPTS)

    for version in versions:
        extract.SYSTEM_PROMPT = PROMPTS[version]   # call_llm reads the prompt from here

        for run in range(1, RUNS + 1):
            out = root / "results" / "prompt_check" / f"{version}_run{run}.json"

            # Keep old answers only if the prompt and the sentence did not change
            done = {}
            if out.exists():
                old = json.loads(out.read_text(encoding="utf-8"))
                if old['prompt'] == PROMPTS[version]:
                    done = {r['text']: r for r in old['results']}

            results = []
            for item in sentences:
                tag = f"{version} run {run} | {item['id']} {item['style']}"

                if item['text'] in done:
                    response = done[item['text']]['extracted']
                else:
                    response = ask(item['text'], tag)

                if response is None:
                    print(f"{tag} | no answer, run the script again")
                    continue

                expected = item['expected']
                diffs = {k: (response[k], expected[k]) for k in expected if response[k] != expected[k]}
                if diffs:
                    print(f"{tag} | {diffs}", flush=True)
                results.append({**item, "extracted": response, "ok": not diffs})

            out.parent.mkdir(parents=True, exist_ok=True)
            report = {"prompt": PROMPTS[version], "llm_model": extract.LLM_MODEL, "results": results}
            out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

            good = sum(r['ok'] for r in results)
            print(f"==> {version} run {run}: {good}/{len(results)}", flush=True)
