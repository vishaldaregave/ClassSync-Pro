# -*- coding: utf-8 -*-
"""Course hotwords -> cloud vocabulary biasing, so recognition is guided toward domain terms.

Course hotwords feed both the local phonetic fixer and optional cloud ASR vocabularies,
biasing recognition toward specialized domain terminology (e.g. Lagrange, eigenvalue, Kirchhoff)
before transcription commits to a misheard word.

Vocabularies are server-side objects cached by hash in a small JSON file next to the records.
At most MAX_TABLES are kept; past that the least recently used entry is recycled in place.
Anything that fails returns None so recognition continues smoothly without hotwords.
"""
import hashlib
import json
import os
import threading
import time

MAX_WORDS = 500          # per vocabulary
MAX_LEN = 15             # characters per word
MAX_TABLES = 8
PREFIX = "classsync"
_LOCK = threading.Lock()


def clean_words(words):
    """Dedupe, strip, drop unsupported entries; keeps first-seen order (course words come first)."""
    out, seen = [], set()
    for w in words or []:
        w = str(w).strip()
        if not w or len(w) > MAX_LEN or w in seen:
            continue
        seen.add(w)
        out.append(w)
        if len(out) >= MAX_WORDS:
            break
    return out


def _lang(w):
    return "en" if all(ord(c) < 128 for c in w) else "zh"


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save(path, d):
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def vocabulary_id(words, model, cache_path, weight=4):
    """vocabulary_id for this word list on `model`, creating or recycling a vocabulary as needed; None on failure."""
    words = clean_words(words)
    if not words:
        return None
    vocab = [{"text": w, "weight": int(weight), "lang": _lang(w)} for w in words]
    key = hashlib.sha1(json.dumps([model, weight, words], ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
    with _LOCK:
        cache = _load(cache_path)
        hit = cache.get(key)
        if hit and hit.get("id"):
            hit["used"] = time.time()
            _save(cache_path, cache)
            return hit["id"]
        try:
            from dashscope.audio.asr import VocabularyService
            vs = VocabularyService()
            same_model = [(k, v) for k, v in cache.items() if v.get("model") == model and v.get("id")]
            if len(same_model) >= MAX_TABLES:
                old_key, old = min(same_model, key=lambda kv: kv[1].get("used", 0))
                vs.update_vocabulary(old["id"], vocab)
                vid = old["id"]
                cache.pop(old_key, None)
            else:
                vid = vs.create_vocabulary(target_model=model, prefix=PREFIX, vocabulary=vocab)
        except Exception as e:
            print(f"[hotwords] Cloud hotword vocabulary unavailable, continuing without hotwords: {e}", flush=True)
            return None
        cache[key] = {"id": vid, "model": model, "words": len(words), "used": time.time()}
        try:
            _save(cache_path, cache)
        except Exception as e:
            print(f"[hotwords] Failed to write hotword vocabulary cache: {e}", flush=True)
        return vid


def for_session(asr_cfg, model):
    """vocabulary_id for the session whose asr config carries `_cloud_hotwords` (set by Session), else None."""
    spec = asr_cfg.get("_cloud_hotwords") or {}
    if not spec.get("words") or not spec.get("cache"):
        return None
    return vocabulary_id(spec["words"], model, spec["cache"], spec.get("weight", 4))
