# -*- coding: utf-8 -*-
"""Recognize the content of whiteboard/PPT screenshots, for use by the class summary, course summary, exam points, mock papers, etc.
If an Aliyun Bailian DashScope key is available, use the Qwen-VL vision model to "read" the board (formulas/figures/text),
otherwise fall back to local RapidOCR text extraction. Results are cached by image filename (both OCR and the model are slow)."""
import os
import json
from functools import lru_cache
from threading import Lock

_BOARD_PROMPT = (
    "This is a photo of a classroom whiteboard or presentation slide. Identify and transcribe text, formulas, diagrams, and table contents as completely as possible, and provide a concise summary of the topic covered (for lecture notes). Output content directly without pleasantries."
)


def _qwen_describe(image_bytes, api_key, model="qwen-vl-max"):
    import base64
    import urllib.request
    b64 = base64.b64encode(image_bytes).decode()
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
            {"type": "text", "text": _BOARD_PROMPT},
        ]}],
    }, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=60) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return (data["choices"][0]["message"]["content"] or "").strip()


_OCR_LOCK = Lock()


@lru_cache(maxsize=1)
def _local_ocr():
    from ocr.adapter import OCRAdapter
    return OCRAdapter({"ocr": {"provider": "rapidocr"}})


def _rapidocr_text(image_bytes):
    with _OCR_LOCK:
        return _local_ocr().extract_text(image_bytes)


def recognize_board(image_bytes, cfg):
    key = (os.environ.get("DASHSCOPE_API_KEY")
           or ((cfg.get("ocr") or {}).get("aliyun") or {}).get("api_key") or "")
    if key:
        try:
            return _qwen_describe(image_bytes, key)
        except Exception:
            pass  # fall back to local when the cloud call fails
    try:
        return _rapidocr_text(image_bytes)
    except Exception:
        return ""


def board_content(session_dir, cfg, *, local_only=False):
    """Recognize all whiteboard shots of one class, return the merged text; cached by filename to shots/board_ocr.json."""
    shots_dir = os.path.join(session_dir, "shots")
    if not os.path.isdir(shots_dir):
        return ""
    cache_p = os.path.join(shots_dir, "board_ocr_local.json" if local_only else "board_ocr.json")
    cache = {}
    if os.path.exists(cache_p):
        try:
            cache = json.load(open(cache_p, encoding="utf-8"))
        except Exception:
            cache = {}
    files = sorted(f for f in os.listdir(shots_dir)
                   if f.lower().endswith((".jpg", ".jpeg", ".png", ".webp")))
    parts, changed = [], False
    for i, f in enumerate(files):
        txt = cache.get(f)
        if not txt:
            try:
                with open(os.path.join(shots_dir, f), "rb") as fh:
                    contents = fh.read()
                    txt = _rapidocr_text(contents) if local_only else recognize_board(contents, cfg)
            except Exception:
                txt = ""
            if txt and txt.strip():
                cache[f] = txt
                changed = True
        if txt and txt.strip():
            parts.append(f"[Whiteboard {i + 1}] {txt.strip()}")
    if changed:
        try:
            json.dump(cache, open(cache_p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        except Exception:
            pass
    return "\n".join(parts)
