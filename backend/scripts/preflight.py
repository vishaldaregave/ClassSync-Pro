"""Offline smoke checks for local models. Run with the project interpreter."""

import argparse
from importlib import metadata
import json
import os
from pathlib import Path
import shutil
import sys
import time
from urllib import error, request

ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "backend" / "service" / "models"
SPEAKER = "3dspeaker_speech_eres2netv2_sv_zh-cn_16k-common.onnx"
PACKAGES = (
    "faster-whisper", "ctranslate2", "onnxruntime", "sherpa-onnx", "numpy",
    "scipy", "soundfile", "sounddevice", "soundcard", "rapidocr-onnxruntime",
    "opencv-python", "pytesseract", "pymupdf", "python-docx", "python-pptx", "aiohttp",
)


def verify(name, probe):
    result = {"status": "missing", "downloaded": False, "loaded": False}
    start = time.perf_counter()
    try:
        probe(result)
        result["status"] = "inference_verified"
    except (FileNotFoundError, ConnectionRefusedError) as exc:
        result["detail"] = str(exc)
    except Exception as exc:
        result.update(status="failed", detail=f"{type(exc).__name__}: {exc}")
    result["probe_seconds"] = round(time.perf_counter() - start, 3)
    return name, result


def whisper(result):
    from faster_whisper import WhisperModel, download_model

    directory = download_model("small", local_files_only=True)
    for name in ("model.bin", "config.json", "tokenizer.json"):
        if not (Path(directory) / name).stat().st_size:
            raise FileNotFoundError(f"Empty Whisper asset: {name}")
    result["downloaded"] = True
    model = WhisperModel(directory, device="cpu", compute_type="int8", cpu_threads=4)
    result.update(loaded=True, device="cpu", compute_type="int8")
    import soundfile
    samples, rate = soundfile.read(ROOT / "eval" / "audio" / "clip_01.wav", dtype="float32")
    if rate != 16000 or samples.ndim != 1 or samples.size == 0:
        raise ValueError("Expected a 16 kHz mono inference fixture")
    segments, _ = model.transcribe(samples, language="en", beam_size=1)
    list(segments)
    result["fixture"] = "Synthetic audio; verifies execution only"


def vad(result):
    import numpy as np
    from backend.service.vad import StreamVAD, FRAME, default_model_path

    model = default_model_path()
    if not Path(model).is_file():
        raise FileNotFoundError(model)
    result["downloaded"] = True
    engine = StreamVAD(model)
    result["loaded"] = True
    probability = engine.prob(np.zeros(FRAME, dtype=np.float32))
    if not 0 <= probability <= 1:
        raise ValueError("Invalid VAD probability")


def speaker(result):
    import numpy as np
    import soundfile
    from backend.service.speaker import _get_extractor

    path = MODELS / SPEAKER
    if not path.is_file():
        raise FileNotFoundError(path)
    result["downloaded"] = True
    engine = _get_extractor(str(path))
    result["loaded"] = True
    samples, rate = soundfile.read(ROOT / "eval" / "audio" / "clip_01.wav", dtype="float32")
    stream = engine.create_stream()
    stream.accept_waveform(rate, samples)
    stream.input_finished()
    if not engine.is_ready(stream):
        raise RuntimeError("Embedding stream not ready")
    embedding = np.asarray(engine.compute(stream))
    if not embedding.size or not np.isfinite(embedding).all() or not np.linalg.norm(embedding):
        raise ValueError("Invalid speaker embedding")
    result["dimensions"] = int(embedding.size)


def ocr_sample():
    import cv2
    import numpy as np

    image = np.full((140, 700, 3), 255, dtype=np.uint8)
    cv2.putText(image, "ClassSync 123", (20, 90), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 0), 4)
    return image


def rapidocr(result):
    from rapidocr_onnxruntime import RapidOCR

    result["downloaded"] = True
    engine = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
    result["loaded"] = True
    lines, _ = engine(ocr_sample())
    if not any("classsync" in line[1].lower() for line in (lines or [])):
        raise ValueError("OCR did not recognize the English smoke fixture")


def tesseract(result):
    import pytesseract

    bundled = MODELS / "tools" / "tesseract" / "tesseract.exe"
    executable = shutil.which("tesseract") or (str(bundled) if bundled.is_file() else None)
    if not executable:
        raise FileNotFoundError("Install Tesseract or add it to PATH")
    pytesseract.pytesseract.tesseract_cmd = executable
    languages = pytesseract.get_languages()
    missing = {"eng", "hin", "mar"} - set(languages)
    if missing:
        raise FileNotFoundError("Missing Tesseract language packs: " + ", ".join(sorted(missing)))
    result.update(downloaded=True, loaded=True, languages=languages)
    if "classsync" not in pytesseract.image_to_string(ocr_sample(), lang="eng+hin+mar", timeout=15).lower():
        raise ValueError("Tesseract did not recognize the English smoke fixture")


def ollama(result, model):
    def api(path, data=None, timeout=5):
        req = request.Request("http://127.0.0.1:11434" + path,
                              data=json.dumps(data).encode() if data else None,
                              headers={"Content-Type": "application/json"})
        try:
            with request.build_opener(request.ProxyHandler({})).open(req, timeout=timeout) as response:
                return json.load(response)
        except error.URLError as exc:
            if isinstance(exc.reason, ConnectionRefusedError):
                raise FileNotFoundError("Start the local Ollama service") from exc
            raise

    models = api("/api/tags").get("models", [])
    result["model"] = model
    if model not in {entry.get("name") for entry in models}:
        raise FileNotFoundError(f"Run ollama pull {model}")
    result["downloaded"] = True
    generated = api("/api/generate", {"model": model, "prompt": "Reply with the word ready.",
                    "stream": False, "keep_alive": 0,
                    "options": {"num_predict": 16, "num_ctx": 1024}}, timeout=120)
    result["loaded"] = bool(generated.get("load_duration"))
    if not generated.get("done") or not str(generated.get("response", "")).strip():
        raise RuntimeError("Ollama returned no generated text")
    result["loaded"] = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ollama-model", default="qwen2.5:3b")
    parser.add_argument("--skip-ollama", action="store_true")
    args = parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    sys.path.insert(0, str(ROOT))
    packages = {}
    for name in PACKAGES:
        try:
            packages[name] = {"status": "installed", "version": metadata.version(name)}
        except metadata.PackageNotFoundError:
            packages[name] = {"status": "missing"}
    probes = {"whisper_small": whisper, "silero": vad, "eres2netv2": speaker,
              "rapidocr": rapidocr, "tesseract": tesseract}
    if not args.skip_ollama:
        probes["ollama"] = lambda result: ollama(result, args.ollama_model)
    models = dict(verify(name, probe) for name, probe in probes.items())
    if args.skip_ollama:
        models["ollama"] = {"status": "disabled"}
    print(json.dumps({"python": sys.executable, "packages": packages, "models": models}, indent=2))
    required = ("whisper_small", "silero", "eres2netv2", "rapidocr")
    if not args.skip_ollama:
        required += ("ollama",)
    return int(any(packages[name]["status"] == "missing" for name in PACKAGES)
               or any(models[name]["status"] != "inference_verified" for name in required))


if __name__ == "__main__":
    raise SystemExit(main())
