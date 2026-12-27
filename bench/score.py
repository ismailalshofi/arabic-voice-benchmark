import csv
import json
from pathlib import Path

# Words that tell us if the time is in the morning or in the evening
PERIOD_WORDS = ['صباح', 'صبح', 'ظهر', 'ضهر', 'عصر', 'مغرب', 'مسا', 'ليل']
GREETINGS = ['صباح الخير', 'صباح النور', 'مساء الخير', 'مساء النور', 'مسا الخير', 'مسا النور']

# True: هبا and هبة are the same name. False: count them as wrong (the strict score)
ACCEPT_SPELLING = True

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))

def clean_name(name):
    # هبة and هبه are the same name
    for letter in ['أ', 'إ', 'آ']:
        name = name.replace(letter, 'ا')
    name = name.replace('ة', 'ه')
    name = name.replace('ى', 'ي')
    return name.strip()

def same_sound(name):
    # هبا / هبة and لما / لمى sound the same, only the last letter is written differently
    words = []
    for word in clean_name(name).split():
        if word[-1] in ['ه', 'ي']:
            word = word[:-1] + 'ا'
        words.append(word.replace('جومانا', 'جمانا').replace('رانا', 'رنا'))
    return ' '.join(words)

def has_period(text):
    # "صباح الخير" is a greeting, it says nothing about the time
    for greeting in GREETINGS:
        text = text.replace(greeting, '')
    
    for word in PERIOD_WORDS:
        if word in text:
            return True
    return False

def to_12h(time):
    # 17:15 -> 5:15
    hour, minute = time.split(':')
    return f"{int(hour) % 12}:{minute}"

def is_same(field, got, expected, text):
    
    if got == expected:
        return True
    
    # One of them is missing
    if got is None or expected is None:
        return False
    
    if field == 'name':
        if ACCEPT_SPELLING and same_sound(got) == same_sound(expected):
            return True
        return clean_name(got) == clean_name(expected)
    
    if field == 'service':
        # Two names for the same service
        return got in ['فحص عيون', 'فحص نظر'] and expected in ['فحص عيون', 'فحص نظر']
    
    if field in ['time', 'new_time'] and not has_period(text):
        # The speaker didn't say morning or evening, so 05:00 and 17:00 are the same
        return to_12h(got) == to_12h(expected)
    
    return False

if __name__ == '__main__':

    root = Path(__file__).resolve().parent.parent

    # Load the 20 cards into a dict
    cards = {}
    for card in read_json(root / "recorder" / "cards.json"):
        cards[card["id"]] = card

    # Load what the speakers said differently from the card
    with open(root / "data" / "checks.csv", 'r', encoding='utf-8') as f:
        checks = list(csv.DictReader(f))

    # Load the speakers who read the card like a list instead of talking
    with open(root / "data" / "speakers.csv", 'r', encoding='utf-8') as f:
        list_readers = [row['speaker'] for row in csv.DictReader(f) if row['reading'] == 'list']

    results = []

    for stt_model in (root / "results/extractions").iterdir():
        
        # Count the correct bookings for each group and style
        correct = {}
        total = {}
        for group in ['natural', 'list', 'all']:
            for style in ['fusha', 'dialect']:
                correct[(group, style)] = 0
                total[(group, style)] = 0

        for speaker in stt_model.iterdir():
            
            reading = 'list' if speaker.name in list_readers else 'natural'
            
            for file in sorted(speaker.glob("c*.json")):
                
                # Read and load the json file
                data = read_json(file)
                card = data['card']
                style = data['style']
                answer = data['extracted']
                
                # Copy the card, then change the fields the speaker said differently
                expected = cards[card].copy()
                for row in checks:
                    if row['speaker'] == speaker.name and row['card'] == card and row['style'] == style:
                        expected[row['field']] = row['said'] or None
                
                # The request itself was unclear, so there is no correct answer to compare with
                if 'skip' in expected:
                    print(f"{stt_model.name} | {speaker.name} {card} {style} | skipped")
                    continue
                
                # Some speakers recorded the two styles in each other's place
                style = expected.get('style', style)
                
                # Compare the answer with the card, field by field
                wrong = {}
                for field in answer:
                    if not is_same(field, answer[field], expected[field], data['input']):
                        wrong[field] = {"got": answer[field], "expected": expected[field]}
                
                # Each clip counts in its own group and in "all"
                for group in [reading, 'all']:
                    total[(group, style)] += 1
                    if not wrong:
                        correct[(group, style)] += 1
                
                if wrong:
                    print(f"{stt_model.name} | {speaker.name} {card} {style} | {wrong}")
                
                # Build the json result for each file
                results.append({
                    "stt_model": stt_model.name,
                    "speaker": speaker.name,
                    "reading": reading,
                    "card": card,
                    "style": style,
                    "correct": not wrong,
                    "wrong": wrong,
                    "text": data['input'],
                })
        
        for group, style in correct:
            print(f"==> {stt_model.name} {group} {style}: {correct[(group, style)]}/{total[(group, style)]}")

    out = root / "results" / "scores.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
