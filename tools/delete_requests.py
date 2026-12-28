"""Carry out the deletion requests that speakers sent from the recording page.

python tools/delete_requests.py          shows who asked and what would be deleted
python tools/delete_requests.py --yes    deletes it, from this computer and from Supabase

Add a speaker code to handle only that speaker: python tools/delete_requests.py <code> --yes
"""
import re
import shutil
import sys

from download import BUCKET, ROOT, call, connect, list_all

if __name__ == '__main__':

    base, key = connect()
    really = '--yes' in sys.argv
    only = [arg for arg in sys.argv[1:] if arg != '--yes']
    requests = 0

    for speaker in only or list_all(base, key, ""):
        if not re.fullmatch(r"s[a-z0-9]{10}", speaker):
            continue
        names = list_all(base, key, speaker)
        if 'delete.json' not in names:
            continue
        requests += 1

        # Every folder of this speaker: recordings, transcripts, extractions
        folders = [f for part in ['data', 'results'] for f in (ROOT / part).rglob(speaker) if f.is_dir()]
        print(f"==> {speaker}: {len(names)} files on Supabase, {len(folders)} folders here")
        if not really:
            continue

        for folder in folders:
            shutil.rmtree(folder)

        # The rows about this speaker in our own files
        for file in (ROOT / 'data').glob('*.csv'):
            lines = file.read_bytes().splitlines(keepends=True)
            kept = [line for line in lines if not line.startswith(speaker.encode() + b',')]
            if kept != lines:
                file.write_bytes(b''.join(kept))

        # The request itself goes last, so a stopped run can be repeated
        others = [f"{speaker}/{name}" for name in names if name != 'delete.json']
        for paths in [others, [f"{speaker}/delete.json"]]:
            if paths:
                call(base, key, f"object/{BUCKET}", {"prefixes": paths}, method="DELETE")

        left = [str(f.relative_to(ROOT)) for part in ['data', 'results'] for f in (ROOT / part).rglob('*')
                if f.is_file() and f.suffix in ['.csv', '.json', '.html'] and speaker.encode() in f.read_bytes()]
        print(f"    deleted. Files that still mention this speaker: {left or 'none'}")

    print(f"{requests} requests" + ('' if really or not requests else ', nothing deleted. Add --yes to delete.'))
