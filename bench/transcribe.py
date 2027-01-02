from datetime import datetime
import logging
import os
import wave

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
    handlers=[logging.StreamHandler(),
              logging.FileHandler("transcribe.log", encoding="utf-8")],
)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("stt")

import base64
import json
import time
from pathlib import Path

import httpx
from elevenlabs import ElevenLabs
from groq import Groq
from dotenv import load_dotenv
from prepare import to_wav

load_dotenv()

# Supported STT models
STT_MODELS = ['whisper-large-v3', 'scribe-v3', 'mai-transcribe-2.5']

# Initialize Groq and Elevenlabs
client = Groq(max_retries=0)
elevenlabs = ElevenLabs(api_key=os.getenv("ELEVENLABS_API_KEY"))

def audio_seconds(path):
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()

def transcribe(dir: str, model):
    
    if model == 'whisper-large-v3':
        
        with open(dir, "rb") as file:
            res = client.audio.transcriptions.create(
            file=(dir.name, file.read()),
            model="whisper-large-v3",
            temperature=0,
            language='ar',
            response_format="verbose_json",
            )
            return res.text, res.model_dump(mode="json")
    
    elif model == 'mai-transcribe-2.5':
        
        # Microsoft's model, through OpenRouter
        with open(dir, "rb") as f:
            audio = base64.b64encode(f.read()).decode()
        res = httpx.post(
            "https://openrouter.ai/api/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {os.getenv('OPEN_ROUTER_API_KEY')}"},
            json={
                "model": "microsoft/mai-transcribe-2.5",
                "language": "ar",
                "temperature": 0,
                "input_audio": {"data": audio, "format": "wav"},
            },
            timeout=60,
        )
        res.raise_for_status()
        return res.json()["text"], res.json()
    
    else:
        with open(dir, "rb") as f:
            res = elevenlabs.speech_to_text.convert(
                file=f,
                model_id="scribe_v3",
                language_code='ar',
                tag_audio_events=False
                )
            return res.text, res.model_dump(mode="json")
            
if __name__ == "__main__":
    
    root = Path(__file__).resolve().parent.parent
    
    for speaker in (root / "data/raw").iterdir():
        
        # The study is about the Damascene dialect only
        if json.loads((speaker / "profile.json").read_text(encoding="utf-8"))["dialect"] != "damascus":
            continue

        latest = {}
        
        folder = root / "data/raw" / speaker 
        for clip in sorted(folder.glob("c*_t*.*")):
            # Break down the clip name and build the latest dict         
            card, style, take = clip.stem.split('_')
            latest[(card, style)] = clip
        
        # Keep a card only if it was recorded in both styles, even if the speaker didn't finish the 5 cards
        latest = {(card, style): clip for (card, style), clip in latest.items()
                  if (card, "fusha") in latest and (card, "dialect") in latest}
        
        for i, ((card, style), clip) in enumerate(latest.items(), 1):
            
            tag = f"[{i}/{len(latest)}] {speaker.name} {card} {style}"

            take = clip.stem.split('_')[2]
            
            # Convert .webm to .wav file
            wav_file = to_wav(clip, root / "data/wav" / speaker.name / f"{clip.stem}.wav")
            
            # Process and transcribe each clip with each model we have
            for model in STT_MODELS:
            
            # Check if the file has been processed already
                out = root / "results" / "transcripts" / model / speaker.name / f"{card}_{style}.json"
                if out.exists() and json.loads(out.read_text(encoding="utf-8"))["take"] == take:
                    log.info(f"{tag} | {model} | skipped")
                    continue
                
                log.info(f"{tag} | {model} | running")
                # Transcribe the clip and return the content
                try:
                    # Groq's free plan allows 10 requests per minute
                    if model == 'whisper-large-v3':
                        time.sleep(6)
                        
                    start = time.perf_counter()
                    text, raw = transcribe(wav_file, model)
                    end = time.perf_counter() - start
                except Exception as e:
                    log.error(f"{tag} | {model} | {e}")
                    continue
            
                # Build the json result for each file  
                result = {
                    "speaker": speaker.name,
                    "model": model,
                    "card": card,
                    "style": style,
                    "take": take,
                    "content": text,
                    "latency": end,
                    "audio_seconds": round(audio_seconds(wav_file), 2),
                    "date": datetime.now().isoformat(timespec="seconds"),
                    "raw": raw,
                }
            

                out.parent.mkdir(parents=True, exist_ok=True)
                with open(out, "w", encoding="utf-8") as f:
                    json.dump(result, f, ensure_ascii=False)
                    log.info(f"{tag} | {model} | done {end:.2f}s")
                