"""Compare what the STT models wrote with the sentences written by hand (WER)."""
import csv
import json
import re
from pathlib import Path

import jiwer

STT_MODELS = ['scribe-v3', 'mai-transcribe-2.5', 'whisper-large-v3']

# Clear typing mistakes in the handwritten file
TYPOS = {'اربد': 'اريد', 'لتصيلح': 'لتصليح', 'طيب الجلدية': 'طبيب الجلدية',
         'الخاص بس': 'الخاص بي', 'يمكنم': 'يمكنكم'}

FILLERS = ['اا', 'ااا', 'اه', 'اهه', 'امم', 'ممم', 'فااا']
ENGLISH = {'alo': 'الو', 'hi': 'هاي', 'okay': 'اوكي', 'doctor': 'دكتور', 'mobile': 'موبايل'}

# The same number, spoken in fusha or in dialect
NUMBERS = {
    '1': ['وحده', 'واحده', 'الواحده'], '2': ['تنتين', 'التانيه'], '3': ['تلاته', 'التالته', 'تلات'],
    '4': ['اربعه', 'الرابعه'], '5': ['خمسه', 'الخامسه'], '6': ['سته', 'السته', 'السادسه'],
    '7': ['سبعه', 'السابعه'], '8': ['تمانه', 'التامنه', 'تمانيه'], '9': ['تسعه', 'التسعه', 'التاسعه'],
    '10': ['عشره', 'العاشره'], '11': ['ايداعش', 'ايدعش', 'ايداش', 'احداش', 'الحاديه_عشره', 'الحاديه_عشر', 'حاديه_عشر', 'الحادي_عشر'],
    '12': ['اتناش', 'طناعش', 'التانيه_عشر'],
    'ونص': ['ونصف', 'والنصف'], 'وربع': ['والربع'], 'وتلت': ['والتلت'],
    'و15': ['وخمسه_عشر'], 'و20': ['وعشرون', 'وعشرين'], 'و30': ['وتلاتون', 'وتلاتين'],
    'و45': ['وخمس_واربعون', 'وخمس_واربعين', 'وخمسه_واربعين', 'وخمسه_واربعون', 'و_45'],
}
# The same word, written in different ways
SAME = {
    'التلاتا': ['التلاته'], 'الاربعا': ['الاربعه', 'الاربع'], 'التنين': ['الاتنين'],
    'انه': ['انو'], 'اي': ['ايه'], 'اياه': ['ياه'], 'موعد': ['موعدا'], 'تليفون': ['تلفون'],
    'التليفون': ['التلفون'], 'تصلحلي': ['تصلح_لي'], 'دانا': ['دانه'], 'رنا': ['رانا'],
    'سلمي': ['سلمه'], 'جمانه': ['جومانا'], 'هبه': ['هبا'],
}


def clean(text):
    # Letters, fillers and punctuation only. The words stay as they are.
    text = re.sub(r"([^\W\d])\1{2,}", r"\1", text.lower())     # بدييي -> بدي
    for word, arabic in ENGLISH.items():
        text = re.sub(rf"\b{word}\b", arabic, text)
    text = re.sub(r"[\u064B-\u0652]", "", text)            # tashkeel
    text = re.sub(r"\w*ـ?-{1,2}(?=\s|$|[^\d\s])", " ", text)  # cut words like صـ--
    text = re.sub(r"[أإآ]", "ا", text).replace('ة', 'ه').replace('ى', 'ي')
    text = re.sub(r"(\d)[-](?=\d)", r"\1", text)             # 090-482-036
    text = re.sub(r"[^\w\s:.]|ـ|(?<!\d)[:.]|[:.](?!\d)", " ", text)
    words = [w for w in text.split() if w not in FILLERS]
    # "ل حلاقه" is one word: "لحلاقه"
    return re.sub(r"\b(ل|ب|و|ال) (?=[^\W\d])", r"\1", ' '.join(words))


def fair(text):
    # Also accept a different spelling of the same word, and 5 instead of خمسة
    text = clean(text)
    for old, new in [('ث', 'ت'), ('ذ', 'ز'), ('ظ', 'ض'), ('ؤ', 'و')]:
        text = text.replace(old, new)
    text = re.sub(r"ا?ءا?\b", "ا", text)                      # مساء -> مسا
    text = re.sub(r"(ك)(ن|ون)\b", r"\1م", text)               # عندكن -> عندكم
    text = re.sub(r"\bعال(?=\w)", "علي ال", text)             # عالساعة -> على الساعة
    text = re.sub(r"\bباسمي\b", "باسم", text)
    for old, new in [(r"[:.]00\b", ""), (r"[:.]15\b", " وربع"), (r"[:.](30|5)\b", " ونص"), (r"[:.](\d\d)\b", r" و\1")]:
        text = re.sub(old, new, text)
    for table in [NUMBERS, SAME]:
        # Longest first, so "التانيه عشر" is 12 and not 2
        pairs = sorted(((old, new) for new, olds in table.items() for old in olds), key=lambda p: -len(p[0]))
        for old, new in pairs:
            text = re.sub(rf"\b{old.replace('_', ' ')}\b", new, text)
    # A phone number is one word, however it was split
    text = re.sub(r"\bصفر\b", "0", text)
    text = re.sub(r"\b(تمانيه|اتنان)\b", lambda m: {'تمانيه': '8', 'اتنان': '2'}[m.group()], text)
    text = re.sub(r"\b0[\d ]{7,}\b", lambda m: m.group().replace(' ', '') + ' ', text)
    return ' '.join(text.split())


if __name__ == '__main__':

    root = Path(__file__).resolve().parent.parent

    with open(root / "data" / "wer-reference.csv", 'r', encoding='utf-8-sig') as f:
        references = list(csv.DictReader(f))

    # Clips where the speaker swapped fusha and dialect
    with open(root / "data" / "checks.csv", 'r', encoding='utf-8') as f:
        real_style = {(r['speaker'], r['card'], r['style']): r['said'] for r in csv.DictReader(f) if r['field'] == 'style'}

    scores = json.loads((root / "results" / "scores.json").read_text(encoding="utf-8"))
    correct = {(s['stt_model'], s['speaker'], s['card'], s['style']): s['correct'] for s in scores}

    results = []

    for model in STT_MODELS:
        for row in references:
            speaker, card, style = row['speaker'], row['card'], row['style']

            file = root / "results" / "transcripts" / model / speaker / f"{card}_{style}.json"
            hypothesis = json.loads(file.read_text(encoding="utf-8"))['content']

            reference = row['text']
            for typo, word in TYPOS.items():
                reference = reference.replace(typo, word)

            style = real_style.get((speaker, card, style), style)
            results.append({
                "stt_model": model, "speaker": speaker, "card": card, "style": style,
                "wer": jiwer.wer(clean(reference), clean(hypothesis)),
                "fair_wer": jiwer.wer(fair(reference), fair(hypothesis)),
                "correct": correct[(model, speaker, card, style)],
                "reference": fair(reference), "hypothesis": fair(hypothesis),
            })

        for style in ['fusha', 'dialect']:
            clips = [r for r in results if r['stt_model'] == model and r['style'] == style]
            wer = sum(r['wer'] for r in clips) / len(clips)
            fair_wer = sum(r['fair_wer'] for r in clips) / len(clips)
            good = sum(r['correct'] for r in clips)
            print(f"==> {model} {style}: WER {wer:.0%}, fair WER {fair_wer:.0%}, correct {good}/{len(clips)}")

    out = root / "results" / "wer.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
