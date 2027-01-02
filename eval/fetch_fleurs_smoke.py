"""Fetch two CC BY 4.0 Google FLEURS Hindi validation fixtures."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen


ROWS_URL = ('https://datasets-server.huggingface.co/rows?dataset=google%2Ffleurs'
            '&config=hi_in&split=validation&offset=0&length=2')
EXPECTED = {
    0: (1602, 'eaf505bbf7f4ce5543af9242678b0a992f11d933a4878685b7bbfd817c4e422d'),
    1: (1601, 'f9910565cad24bb9a7a3129d1e6a171393fd041d339f961c8233ba0bd1276fef'),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New directory outside the repository')
    args = parser.parse_args()
    with urlopen(ROWS_URL, timeout=20) as response:
        rows = {entry['row_idx']: entry['row'] for entry in json.load(response)['rows']}
    clips = {}
    for index, (identifier, checksum) in EXPECTED.items():
        row = rows[index]
        if row['id'] != identifier or not row['raw_transcription'].strip():
            raise ValueError(f'Unexpected reference at row {index}')
        with urlopen(row['audio'][0]['src'], timeout=20) as response:
            pcm = response.read(2 * 1024 * 1024)
        if hashlib.sha256(pcm).hexdigest() != checksum:
            raise ValueError(f'Unexpected WAV at row {index}')
        clips[index] = (pcm, row['raw_transcription'])
    args.output.mkdir(parents=True, exist_ok=False)
    for index, (pcm, transcript) in clips.items():
        (args.output / f'{index}.wav').write_bytes(pcm)
        (args.output / f'{index}.txt').write_text(transcript, encoding='utf-8')


if __name__ == '__main__':
    main()
