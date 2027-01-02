# Arabic Voice Benchmark

**When a customer speaks Damascene Arabic instead of Modern Standard Arabic (MSA), how often does a voice agent get the booking wrong, and where does it break?**

Speech-to-text models are usually compared by word error rate (WER). WER counts wrong words, but it does not tell you whether the task succeeded: one wrong word in a greeting is harmless, and one wrong word in the time ruins the booking. This benchmark measures the outcome a business cares about: **was the whole booking extracted correctly?**

> **Status: in progress.** Recording is still open. Results will be added here after it closes.

## Questions

1. How much does booking success drop from MSA to Damascene Arabic, for the same speaker and the same request?
2. Which fields break: name, service, day, time or phone number?
3. Does the error come from speech-to-text or from the LLM?
4. Does a high WER mean the booking fails?

## How it works

```
card  →  speaker records it twice  →  speech-to-text  →  LLM  →  JSON  →  score
         (MSA and Damascene)          (3 models)        (fixed)          (against the card)
```

1. **Cards.** 20 booking requests (`recorder/cards.json`) with invented names and phone numbers: easy bookings, hard times, phone numbers, changes and cancellations.
2. **Recording.** Each speaker gets 5 cards and says each one in MSA and in Damascene Arabic, in their own words, on their own phone: 10 clips per speaker.
3. **Listening.** Every clip is checked by ear. If the speaker said something different from the card, the expected answer is changed to what they really said.
4. **Transcription.** All models get the same 16 kHz mono audio.
5. **Extraction.** One fixed LLM turns each transcript into a booking. It never sees the card.
6. **Scoring.** A booking is correct only if **every field** is correct.

| Part | Model |
|---|---|
| Speech-to-text | Whisper large-v3 (Groq), Scribe v3 (ElevenLabs), MAI-Transcribe 2.5 (Microsoft, through OpenRouter) |
| Extraction | `gemini-3.5-flash-lite`, temperature 0, JSON schema output |

### Example

A `change` request and the answer the system should return:

```json
{
  "action": "change",
  "name": "كريم سلوم",
  "service": "طبيب أسنان",
  "phone": null,
  "day": "الاثنين",
  "time": "17:00",
  "new_day": "الأربعاء",
  "new_time": "18:15"
}
```

## Scoring rules

- Spelling variants of the same name are accepted (هبة / هبا). Different names are not.
- If the speaker did not say morning or evening, 05:00 and 17:00 both count as correct.
- If the speaker corrects themselves, the last thing they said counts.
- If the transcript is right and the JSON is wrong, it is an LLM error.
- Speakers who read the card aloud like a list are reported separately from those who spoke naturally.
- A card counts only if the same speaker recorded it in both styles. Speakers who stopped before the fifth card are included with the cards they completed. This was decided on 2 January 2027, before any of their clips were processed. Until then only speakers who finished all five cards were included.
- The main result uses extraction prompt version 1, frozen before the main run. Prompt version 2 is a separate experiment: it was tuned on the first speakers, so only speakers processed after it was frozen are a fair test of it.
- WER is computed on a random sample of clips transcribed by hand, with and without normalising dialect spelling.

## Run it

You need Python 3.13, [ffmpeg](https://ffmpeg.org) on your PATH, and API keys for Groq, ElevenLabs, OpenRouter and Gemini.

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux and macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then add your keys
```

The recordings are private and are not in this repository. To use your own, put them here:

```
data/raw/<speaker>/<card>_<style>_t<take>.webm     c07_dialect_t1.webm, c07_fusha_t1.webm
data/raw/<speaker>/profile.json                    {"dialect": "damascus"}, other dialects are skipped
data/checks.csv       speaker,card,style,field,said,note    what the speaker said differently from the card
data/speakers.csv     speaker,reading,note                  reading = list for speakers who read the card aloud
data/wer-reference.csv    speaker,card,style,text    hand-written transcripts, only for wer.py
```

Then run the steps in order:

```bash
python bench/transcribe.py      # audio      → results/transcripts
python bench/extract.py         # transcript → results/extractions
python bench/score.py           # bookings   → results/scores.json
```

Finished files are skipped, so you can stop and run a step again at any time.

| Script | What it does |
|---|---|
| `bench/check_llm.py` | Tests the LLM alone on 20 correct sentences |
| `bench/wer.py` | WER against hand-written transcripts, next to booking success |
| `bench/compare_prompts.py` | Prompt 1 against prompt 2 on 32 test sentences, 3 runs each |
| `bench/extract_v2.py`, `bench/score_prompts.py` | Prompt 1 against prompt 2 on the real clips |
| `recorder/` | The recording page (plain HTML and JavaScript, uploads to Supabase) |
| `supabase/setup.sql` | Storage rules and the participant counter for the recording page |
| `tools/delete_requests.py` | Carries out the deletion requests sent from the recording page |

## Limits

- Small sample. Speakers were recruited through friends and social media, and most are under 30.
- Damascene Arabic only. It says nothing about other Syrian dialects.
- Short, scripted requests in one domain, not real phone calls: there is no phone-line audio and no back-and-forth.
- One person checked the recordings and wrote the reference transcripts.
- Hosted models can change over time. Every result file stores the model name and the date.

## Privacy

Speakers agreed to take part and gave no names. Audio is published only for those who separately agreed to it, and any speaker can ask for their recordings to be deleted. Copies that others downloaded after publication cannot be recalled.

## Author

Ismail Alshofi, AI engineer

## License

The code is under the [MIT License](LICENSE). It does not cover the recordings.
