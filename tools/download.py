"""Download new recordings from Supabase into data/raw/<speaker>/.

Needs SUPABASE_SECRET_KEY in .env. Files already on disk are skipped.
Run: python tools/download.py
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
BUCKET = "recordings"
SKIP = {"stest000000", "s7keb6n63fd"}  # our own test uploads


def read_env():
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip().strip("\"'")
    return env


def call(base, key, path, body=None, method=None):
    headers = {"apikey": key, "User-Agent": "benchmark-download"}
    if key.startswith("eyJ"):  # old service_role key
        headers["Authorization"] = f"Bearer {key}"
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(f"{base}/storage/v1/{path}", data=data, headers=headers, method=method)
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def list_all(base, key, prefix):
    items = []
    while True:
        page = json.loads(call(base, key, f"object/list/{BUCKET}",
                               {"prefix": prefix, "limit": 100, "offset": len(items),
                                "sortBy": {"column": "name", "order": "asc"}}))
        items += page
        if len(page) < 100:
            return [item["name"] for item in items]


def connect():
    config = (ROOT / "recorder" / "config.js").read_text(encoding="utf-8-sig")
    base = re.search(r"https://[a-z0-9]+\.supabase\.co", config).group(0)
    key = read_env().get("SUPABASE_SECRET_KEY", "") if (ROOT / ".env").exists() else ""
    if not key or key.startswith("sb_publishable_"):
        raise SystemExit("Put the Supabase secret key in .env as SUPABASE_SECRET_KEY")
    return base, key


def main():
    base, key = connect()

    speakers = [s for s in list_all(base, key, "") if s not in SKIP and re.fullmatch(r"s[a-z0-9]{10}", s)]
    new = 0
    for speaker in speakers:
        folder = RAW / speaker
        names = [n for n in list_all(base, key, speaker) if re.fullmatch(r"[\w.]+", n)]
        if "delete.json" in names:
            print(f"{speaker}  ASKED FOR DELETION: run python tools/delete_requests.py")
            continue
        folder.mkdir(parents=True, exist_ok=True)
        for name in names:
            target = folder / name
            if not target.exists():
                content = call(base, key, f"object/authenticated/{BUCKET}/{urllib.parse.quote(f'{speaker}/{name}')}")
                partial = folder / (name + ".part")
                partial.write_bytes(content)
                partial.replace(target)
                new += 1
        clips = {re.sub(r"_t\d+\..*", "", n) for n in names if not n.endswith(".json")}
        print(f"{speaker}  {len(clips):>2} clips  {'finished' if 'done.json' in names else 'not finished'}")
    print(f"{len(speakers)} speakers, {new} new files")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as error:
        raise SystemExit(f"Supabase answered {error.code}: {error.read().decode(errors='replace')[:300]}")
