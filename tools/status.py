"""Show every speaker in one page. Run tools/download.py first to get the latest.

Usage: python tools/status.py
"""
import csv
import html
import json
import webbrowser
from datetime import datetime
from pathlib import Path

TESTS = ['sm2f8d6sh4v']  # our own test, not a real person
GENDER = {'male': 'ذكر', 'female': 'أنثى', 'na': '-'}
STT_MODELS = ['whisper-large-v3', 'scribe-v3', 'mai-transcribe-2.5']


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


if __name__ == '__main__':

    root = Path(__file__).resolve().parent.parent

    with open(root / "data" / "speakers.csv", 'r', encoding='utf-8') as f:
        list_readers = [row['speaker'] for row in csv.DictReader(f) if row['reading'] == 'list']

    people = []
    for speaker in (root / "data" / "raw").iterdir():
        if speaker.name in TESTS or not (speaker / "profile.json").exists():
            continue

        profile = read_json(speaker / "profile.json")
        # Count each card + style once, even if it was recorded twice
        clips = {clip.stem.rsplit('_', 1)[0] for clip in speaker.glob("c*_t*.*")}

        if (speaker / "done.json").exists():
            status = 'خلّص'
        elif clips:
            status = 'وقف بالنص'
        else:
            status = 'ما سجّل'

        texts = 0
        for model in STT_MODELS:
            texts += len(list((root / "results" / "transcripts" / model / speaker.name).glob("c*.json")))

        started = datetime.fromisoformat(profile['started_at'].replace('Z', '+00:00')).astimezone()
        people.append({
            'الرمز': speaker.name,
            'الحالة': status,
            'التسجيلات': f"{len(clips)}/10",
            'التفريغ': f"{texts}/{10 * len(STT_MODELS)}" if status == 'خلّص' else '-',
            'العمر': profile['age'],
            'الجنس': GENDER.get(profile['gender'], '-'),
            'اللهجة': 'شامي' if profile['dialect'] == 'damascus' else 'غير شامي',
            'الأسلوب': '-' if status != 'خلّص' else 'قراءة' if speaker.name in list_readers else 'طبيعي',
            'نشر الصوت': 'موافق' if profile['consent']['publish_audio'] else 'لأ',
            'البداية': started.strftime('%m-%d %H:%M'),
        })

    # Finished first, then the newest
    order = ['خلّص', 'وقف بالنص', 'ما سجّل']
    people.sort(key=lambda p: p['البداية'], reverse=True)
    people.sort(key=lambda p: order.index(p['الحالة']))

    counts = {status: sum(p['الحالة'] == status for p in people) for status in order}
    natural = sum(p['الأسلوب'] == 'طبيعي' for p in people)

    head = ''.join(f"<th>{name}</th>" for name in people[0])
    rows = ''
    for person in people:
        cells = ''.join(f"<td>{html.escape(str(value))}</td>" for value in person.values())
        rows += f"<tr class='s{order.index(person['الحالة'])}'>{cells}</tr>\n"

    page = f"""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>المتحدثين</title><style>
body{{font:16px/1.6 "Segoe UI",Tahoma,sans-serif;color:#14213d;background:#f4f6f9;max-width:1100px;margin:auto;padding:24px 16px}}
h1{{font-size:24px;margin:0}}.soft{{color:#51607a;margin:4px 0 16px}}.big{{font-size:18px;margin:0 0 4px}}
.wrap{{overflow-x:auto;background:#fff;border:1px solid #cbd5e1;border-radius:10px}}table{{border-collapse:collapse;width:100%}}
th,td{{padding:8px 12px;text-align:start;white-space:nowrap;border-bottom:1px solid #e3e8ef}}th{{color:#51607a;font-weight:600}}
td:first-child{{font-family:Consolas,monospace}}.s0 td:nth-child(2){{font-weight:700}}.s1,.s2{{color:#6b7890}}
</style></head><body><h1>المتحدثين</h1><p class="soft">آخر تحديث: {datetime.now():%Y-%m-%d %H:%M}</p>
<p class="big"><b>{counts['خلّص']} خلّصوا</b> من {len(people)} (طبيعي: {natural}، والهدف 20)</p>
<p class="soft">وقفوا بالنص: {counts['وقف بالنص']}، ما سجّلوا شي: {counts['ما سجّل']}</p>
<div class="wrap"><table><tr>{head}</tr>{rows}</table></div></body></html>"""

    out = root / "data" / "status.html"
    out.write_text(page, encoding="utf-8")
    print(f"{counts['خلّص']} finished of {len(people)}, {natural} natural. Saved: {out}")
    webbrowser.open(out.as_uri())
