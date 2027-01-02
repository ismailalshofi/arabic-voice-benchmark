"""Prompt experiment: run prompt version 2 on the same transcripts. The main results stay in results/extractions."""
import json
import sys
from datetime import datetime
from pathlib import Path

import extract
from check_llm import ask
from static.extractor_prompt_v2 import PROMPT_VERSION, SYSTEM_PROMPT


# MAI was added to the prompt experiment on 29 December
STT_MODELS = ["scribe-v3", "whisper-large-v3", "mai-transcribe-2.5"]


if __name__ == '__main__':

    root = Path(__file__).resolve().parent.parent
    extract.SYSTEM_PROMPT = SYSTEM_PROMPT   # call_llm reads the prompt from here

    # "python bench/extract_v2.py <speaker> ..." runs only these speakers
    speakers = sys.argv[1:]

    for stt_model in [root / "results/transcripts" / name for name in STT_MODELS]:
        for speaker in sorted(stt_model.iterdir()):
            if speakers and speaker.name not in speakers:
                continue

            for file in sorted(speaker.glob("c*.json")):
                data = json.loads(file.read_text(encoding="utf-8"))
                tag = f"{stt_model.name} | {speaker.name} {data['card']} {data['style']}"

                out = root / "results" / "extractions_v2" / stt_model.name / speaker.name / file.name
                if out.exists():
                    old = json.loads(out.read_text(encoding="utf-8"))
                    if old['input'] == data['content'] and old['prompt'] == SYSTEM_PROMPT:
                        continue

                extracted = ask(data['content'], tag)
                if extracted is None:
                    print(f"{tag} | no answer, run the script again", flush=True)
                    continue

                result = {
                    "speaker": speaker.name,
                    "stt_model": stt_model.name,
                    "card": data['card'],
                    "style": data['style'],
                    "take": data['take'],
                    "input": data['content'],
                    "extracted": extracted,
                    "llm_model": extract.LLM_MODEL,
                    "prompt_version": PROMPT_VERSION,
                    "prompt": SYSTEM_PROMPT,
                    "date": datetime.now().isoformat(timespec="seconds"),
                }
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")

            print(f"{stt_model.name} | {speaker.name} | done", flush=True)
