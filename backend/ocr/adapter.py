# -*- coding: utf-8 -*-
"""OCR and Vision adapter replacing external cloud dependencies (e.g. DashScope).

Supports:
  1. Tesseract OCR with English, Hindi, and Marathi (eng+hin+mar)
  2. RapidOCR / PaddleOCR local runtime
  3. Optional self-hosted OpenAI-compatible vision models (e.g., Ollama/vLLM Qwen2-VL, LLaVA)
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class OCRAdapter:
    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        cfg = cfg or {}
        self.ocr_cfg = cfg.get("ocr", {})
        self.provider = self.ocr_cfg.get("provider", "rapidocr")
        self.tesseract_langs = self.ocr_cfg.get("tesseract_languages", "eng+hin+mar")
        bundled = Path(__file__).resolve().parents[1] / "service" / "models" / "tools" / "tesseract" / "tesseract.exe"
        self.tesseract_cmd = self.ocr_cfg.get("tesseract_cmd") or shutil.which("tesseract") or (str(bundled) if bundled.is_file() else None)
        self.vision_base_url = (
            os.environ.get("VISION_BASE_URL")
            or self.ocr_cfg.get("vision_base_url")
            or "http://localhost:11434/v1"
        ).rstrip("/")
        self.vision_model = self.ocr_cfg.get("vision_model", "qwen2-vl:7b")
        self._rapid_ocr = None

    def _get_rapid_ocr(self):
        if self._rapid_ocr is None:
            try:
                from rapidocr_onnxruntime import RapidOCR
                self._rapid_ocr = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
            except Exception as e:
                print(f"[ocr] RapidOCR init note: {e}")
        return self._rapid_ocr

    def extract_text(self, image_bytes: bytes) -> str:
        """Extract text from an image using local OCR engines."""
        if not image_bytes:
            return ""

        # Option 1: Tesseract OCR (eng+hin+mar)
        if self.provider == "tesseract":
            try:
                import pytesseract
                from PIL import Image, ImageOps
                import io
                if self.tesseract_cmd:
                    pytesseract.pytesseract.tesseract_cmd = self.tesseract_cmd
                with Image.open(io.BytesIO(image_bytes)) as source:
                    img = ImageOps.exif_transpose(source).convert("RGB")
                    return pytesseract.image_to_string(img, lang=self.tesseract_langs, timeout=20)
            except Exception as e:
                print(f"[ocr] Tesseract note ({e}), falling back to RapidOCR")

        # Option 2: Local RapidOCR
        ocr = self._get_rapid_ocr()
        if ocr is not None:
            try:
                result, _ = ocr(image_bytes)
                if result:
                    return "\n".join(line[1] for line in result)
            except Exception as e:
                print(f"[ocr] RapidOCR error: {e}")

        return ""

    def analyze_image_with_vision(self, image_bytes: bytes, prompt: str) -> str:
        """Analyze image using a self-hosted OpenAI-compatible vision model."""
        b64 = base64.b64encode(image_bytes).decode("ascii")
        url = f"{self.vision_base_url}/chat/completions"
        payload = {
            "model": self.vision_model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
        }

        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=45) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"[ocr] Vision model error: {e}")
            # Fallback to local OCR text
            return self.extract_text(image_bytes)
