"""Compare the bookings of prompt 1 and prompt 2 on the same transcripts."""
import csv
import json
from pathlib import Path

from score import is_same, read_json


if __name__ == '__main__':

    root = Path(__file__).resolve().parent.parent
    cards = {card["id"]: card for card in read_json(root / "recorder" / "cards.json")}

    with open(root / "data" / "checks.csv", 'r', encoding='utf-8') as f:
        checks = list(csv.DictReader(f))
    with open(root / "data" / "speakers.csv", 'r', encoding='utf-8') as f:
        list_readers = [row['speaker'] for row in csv.DictReader(f) if row['reading'] == 'list']

    results = []

    for file in sorted((root / "results/extractions_v2").glob("*/*/c*.json")):
        new = read_json(file)
        old = read_json(root / "results/extractions" / file.relative_to(root / "results/extractions_v2"))
        speaker, card, style = new['speaker'], new['card'], new['style']

        expected = cards[card].copy()
        for row in checks:
            if row['speaker'] == speaker and row['card'] == card and row['style'] == style:
                expected[row['field']] = row['said'] or None
        if 'skip' in expected:
            continue

        wrong = {}
        for version, data in [('v1', old), ('v2', new)]:
            answer = data['extracted']
            wrong[version] = {k: (answer[k], expected[k]) for k in answer
                              if not is_same(k, answer[k], expected[k], data['input'])}

        results.append({"stt_model": new['stt_model'], "speaker": speaker, "card": card,
                        "style": expected.get('style', style),
                        "reading": 'list' if speaker in list_readers else 'natural',
                        "v1": wrong['v1'], "v2": wrong['v2'], "text": new['input']})

    for model in ['scribe-v3', 'mai-transcribe-2.5', 'whisper-large-v3']:
        for reading in ['natural', 'list']:
            for style in ['fusha', 'dialect']:
                clips = [r for r in results if (r['stt_model'], r['reading'], r['style']) == (model, reading, style)]
                old = sum(not r['v1'] for r in clips)
                new = sum(not r['v2'] for r in clips)
                print(f"==> {model} {reading} {style}: v1 {old}, v2 {new} of {len(clips)}")

    for r in results:
        if r['v1'] != r['v2']:
            change = 'FIXED' if not r['v2'] else 'BROKEN' if not r['v1'] else 'CHANGED'
            print(change, r['stt_model'], r['speaker'], r['card'], r['style'], '| v1', r['v1'], '| v2', r['v2'], '|', r['text'])

    out = root / "results" / "scores_prompts.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
