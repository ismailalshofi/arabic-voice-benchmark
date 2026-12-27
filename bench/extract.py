from datetime import datetime
import logging
from static.extractor_prompt import PROMPT_VERSION, SYSTEM_PROMPT
from static.services import SERVICES

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
    handlers=[logging.StreamHandler(),
              logging.FileHandler("extract.log", encoding="utf-8")],
)
for name in ("httpx", "httpx2", "google_genai"):
    logging.getLogger(name).setLevel(logging.WARNING)
log = logging.getLogger("extract")

import json
import time
from pathlib import Path
from typing import Literal
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel

load_dotenv()
client = genai.Client()
LLM_MODEL = 'gemini-3.5-flash-lite'  # pinned: must stay the same for the whole study
PAUSE = 4.5  # seconds between calls, to stay under the free per-minute limit

Action = Literal["book", "change", "cancel"]
Day = Literal["السبت", "الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة"]
Service = Literal[tuple(SERVICES)]


class LLMResponse(BaseModel):
    action: Action | None
    name: str | None
    service: Service | None # type: ignore
    phone: str | None
    day: Day | None
    time: str | None
    new_day: Day | None
    new_time: str | None
    

def call_llm(content: str):
    # Attach the services to the system prompt
    system_prompt = SYSTEM_PROMPT.replace('SERVICES_LIST', '، '.join(SERVICES))
    
    # Call the LLM
    response = client.models.generate_content(
        model=LLM_MODEL,
        contents=content,
        config=types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0,
            response_mime_type='application/json',
            response_schema=LLMResponse
        )
    )
    return response
            
if __name__ == "__main__":
    
    root = Path(__file__).resolve().parent.parent
    
    for stt_model in (root / "results/transcripts").iterdir():

        for speaker in stt_model.iterdir():
            files = sorted(speaker.glob("c*.json"))
            
            for i, file in enumerate(files, 1):
                
                # Read and load the json file
                with open(file, 'r', encoding='utf-8') as json_content:
                    data = json.load(json_content)
                
                tag = f"[{i}/{len(files)}] {speaker.name} {data['card']} {data['style']}"

                out = root / "results" / "extractions" / stt_model.name / speaker.name / f"{data['card']}_{data['style']}.json"
                if out.exists():
                    # Skip only if the text, the prompt and the LLM are all unchanged
                    old = json.loads(out.read_text(encoding="utf-8"))
                    if (old["input"] == data["content"]
                            and old["prompt_version"] == PROMPT_VERSION
                            and old["llm_model"] == LLM_MODEL):
                        log.info(f"{tag} | {stt_model.name} | skipped")
                        continue
                
                log.info(f"{tag} | {stt_model.name} | running")
                time.sleep(PAUSE)
                try:
                    # Extract the booking details from the transcript
                    start = time.perf_counter()
                    res = call_llm(content=data['content'])
                    end = time.perf_counter() - start
                    if res.parsed is None:
                        raise ValueError(f"no valid JSON in the answer: {res.text}")
                    extracted = res.parsed.model_dump()
                except Exception as e:
                    log.error(f"{tag} | {stt_model.name} | {e}")
                    continue
                
                # Build the json result for each file  
                result = {
                    "speaker": speaker.name,
                    "stt_model": stt_model.name,
                    "card": data['card'],
                    "style": data['style'],
                    "take": data['take'],
                    "input": data['content'],
                    "extracted": extracted,
                    "llm_model": LLM_MODEL,
                    "prompt_version": PROMPT_VERSION,
                    "latency": end,
                    "date": datetime.now().isoformat(timespec="seconds"),
                    "raw": res.model_dump(mode="json"),
                }

                out.parent.mkdir(parents=True, exist_ok=True)
                
                # Build the text first, so a failed save can't leave a half-written file
                text = json.dumps(result, ensure_ascii=False)
                out.write_text(text, encoding="utf-8")
                log.info(f"{tag} | {stt_model.name} | done {end:.2f}s")
                