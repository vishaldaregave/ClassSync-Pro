"""Provision the local inference assets without replacing cached models."""

import os
from pathlib import Path
import shutil
from urllib.request import urlopen

from preflight import MODELS, SPEAKER


def require_space(path, gib):
    path.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(path).free < gib * 2**30:
        raise RuntimeError(f"Need {gib} GiB of free space at {path}")


def asset(url, path):
    if path.is_file() and path.stat().st_size:
        return
    require_space(path.parent, 0.125)
    partial = path.with_suffix(path.suffix + '.part')
    with urlopen(url, timeout=60) as response, partial.open('wb') as output:
        shutil.copyfileobj(response, output, length=1024 * 1024)
    partial.replace(path)


def provision_speech():
    os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY', '1')
    from faster_whisper import download_model
    from huggingface_hub.constants import HF_HUB_CACHE

    try:
        directory = Path(download_model('small', local_files_only=True))
        if not (directory / 'model.bin').stat().st_size:
            raise FileNotFoundError(directory / 'model.bin')
    except OSError:
        require_space(Path(HF_HUB_CACHE), 1)
        download_model('small')
    asset('https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/' + SPEAKER,
          MODELS / SPEAKER)


def main():
    provision_speech()
    tesseract = MODELS / 'tools' / 'tesseract'
    if (tesseract / 'tesseract.exe').is_file():
        for language in ('eng', 'hin', 'mar'):
            asset(f'https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/{language}.traineddata',
                  tesseract / 'tessdata' / f'{language}.traineddata')


if __name__ == '__main__':
    main()
