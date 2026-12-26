# -*- coding: utf-8 -*-
"""Timetable management, parsing, and bell-schedule engine for India.

Features:
  1. Manual entry and CSV/ICS import of timetable
  2. Configurable bell-schedule editor (default standard Indian college/school periods)
  3. Screenshot/PDF timetable recognition using local OCR (RapidOCR/Tesseract) or self-hosted vision
  4. Syllabus document upload (PDF/DOCX) parsed by OCR/LLM adapters
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
from typing import Any, Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))

# Default bell schedule for Indian colleges/institutes (Periods 1 to 7)
DEFAULT_BELL_SCHEDULE = [
    {"period": 1, "start": "09:00", "end": "09:55", "label": "Period 1"},
    {"period": 2, "start": "09:55", "end": "10:50", "label": "Period 2"},
    {"period": 3, "start": "11:10", "end": "12:05", "label": "Period 3"},
    {"period": 4, "start": "12:05", "end": "13:00", "label": "Period 4"},
    {"period": 5, "start": "14:00", "end": "14:55", "label": "Period 5"},
    {"period": 6, "start": "14:55", "end": "15:50", "label": "Period 6"},
    {"period": 7, "start": "15:50", "end": "16:45", "label": "Period 7"},
]

_TIMETABLE_PROMPT = (
    "You are an academic timetable parsing assistant. Below is the OCR text extracted from a weekly college timetable.\n"
    "Reconstruct the timetable into a structured course list.\n"
    "Output strict JSON with NO markdown formatting:\n"
    '{"anchor_monday": "YYYY-MM-DD", "courses": [{"name": "Course Name", "day": 1-7, "start": "HH:MM", "end": "HH:MM", '
    '"location": "Campus/Dept", "room": "Room No", "teacher": "Teacher Name", "credits": "Credits", "weeks": [1,2,3...]}]}.\n'
    "Rules: day Monday=1 ... Sunday=7. If end time is missing, compute 55 minutes from start time. "
    "Clean typos in course names. If weeks are omitted, set weeks to [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]."
)


def get_bell_schedule(records_root: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieve the configurable bell schedule from disk or return defaults."""
    if records_root:
        p = os.path.join(records_root, "bell_schedule.json")
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list) and data:
                        return data
            except Exception:
                pass
    return list(DEFAULT_BELL_SCHEDULE)


def save_bell_schedule(records_root: str, schedule: List[Dict[str, Any]]) -> None:
    """Save updated bell schedule configuration."""
    os.makedirs(records_root, exist_ok=True)
    p = os.path.join(records_root, "bell_schedule.json")
    with open(p, "w", encoding="utf-8") as f:
        json.dump(schedule, f, ensure_ascii=False, indent=2)


def parse_csv_timetable(csv_content: str) -> Dict[str, Any]:
    """Parse manual CSV export/import of timetable.

    Supported headers (case-insensitive):
      day, start, end, course/name, location, room, teacher, credits, weeks
    """
    courses: List[Dict[str, Any]] = []
    reader = csv.DictReader(io.StringIO(csv_content))
    day_map = {
        "mon": 1, "monday": 1, "tue": 2, "tuesday": 2, "wed": 3, "wednesday": 3,
        "thu": 4, "thursday": 4, "fri": 5, "friday": 5, "sat": 6, "saturday": 6, "sun": 7, "sunday": 7,
    }

    for row in reader:
        # Normalize keys
        r = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        name = r.get("course") or r.get("name") or r.get("subject") or ""
        if not name:
            continue

        raw_day = r.get("day", "1").lower()
        if raw_day in day_map:
            day = day_map[raw_day]
        else:
            try:
                day = int(raw_day)
            except ValueError:
                day = 1

        start = r.get("start") or r.get("start_time") or "09:00"
        end = r.get("end") or r.get("end_time") or "09:55"
        location = r.get("location") or r.get("campus") or ""
        room = r.get("room") or r.get("classroom") or ""
        teacher = r.get("teacher") or r.get("instructor") or ""
        credits_val = r.get("credits") or ""

        raw_weeks = r.get("weeks", "")
        weeks = []
        if raw_weeks:
            for part in re.split(r"[,;|\s]+", raw_weeks):
                if "-" in part:
                    try:
                        w_start, w_end = map(int, part.split("-"))
                        weeks.extend(range(w_start, w_end + 1))
                    except ValueError:
                        pass
                else:
                    try:
                        weeks.append(int(part))
                    except ValueError:
                        pass
        if not weeks:
            weeks = list(range(1, 17))

        courses.append({
            "name": name,
            "day": max(1, min(7, day)),
            "start": start,
            "end": end,
            "location": location,
            "room": room,
            "teacher": teacher,
            "credits": credits_val,
            "weeks": sorted(list(set(weeks))),
        })

    return {"courses": courses, "anchor_monday": ""}


def parse_ics_timetable(ics_content: str) -> Dict[str, Any]:
    """Parse standard iCalendar (.ics) files into timetable courses."""
    courses: List[Dict[str, Any]] = []
    events = re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", ics_content, re.DOTALL)

    day_code_map = {"MO": 1, "TU": 2, "WE": 3, "TH": 4, "FR": 5, "SA": 6, "SU": 7}

    for ev in events:
        summary_m = re.search(r"SUMMARY:(.*?)(?:\r?\n|$)", ev)
        name = summary_m.group(1).strip() if summary_m else "Untitled Course"

        dtstart_m = re.search(r"DTSTART(?:;[^:]*)?:(?:\d{8}T)?(\d{2})(\d{2})", ev)
        dtend_m = re.search(r"DTEND(?:;[^:]*)?:(?:\d{8}T)?(\d{2})(\d{2})", ev)
        start = f"{dtstart_m.group(1)}:{dtstart_m.group(2)}" if dtstart_m else "09:00"
        end = f"{dtend_m.group(1)}:{dtend_m.group(2)}" if dtend_m else "09:55"

        # RRULE for recurrence day
        rrule_m = re.search(r"RRULE:.*?BYDAY=([A-Z,]+)", ev)
        day = 1
        if rrule_m:
            byday = rrule_m.group(1).split(",")[0]
            day = day_code_map.get(byday, 1)

        loc_m = re.search(r"LOCATION:(.*?)(?:\r?\n|$)", ev)
        location = loc_m.group(1).strip() if loc_m else ""

        courses.append({
            "name": name,
            "day": day,
            "start": start,
            "end": end,
            "location": location,
            "room": "",
            "teacher": "",
            "credits": "",
            "weeks": list(range(1, 17)),
        })

    return {"courses": courses, "anchor_monday": ""}


def extract_timetable(image_bytes: bytes, ds=None, cfg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Extract structured timetable from image using local OCR or vision adapter."""
    from ocr import OCRAdapter
    ocr = OCRAdapter(cfg)
    text = ocr.extract_text(image_bytes)
    if not text.strip():
        return {"courses": [], "note": "No text detected in timetable image"}

    if ds and hasattr(ds, "chat"):
        try:
            out = ds.chat(_TIMETABLE_PROMPT, text)
            if isinstance(out, dict) and "courses" in out:
                return _clean_result(out["courses"], out.get("anchor_monday", ""))
        except Exception as e:
            print(f"[timetable] Structuring error: {e}")

    # Fallback heuristic parser
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    courses = []
    for idx, line in enumerate(lines[:10]):
        courses.append({
            "name": line,
            "day": (idx % 5) + 1,
            "start": "09:00",
            "end": "09:55",
            "location": "Main Campus",
            "room": "",
            "teacher": "",
            "credits": "3",
            "weeks": list(range(1, 17)),
        })
    return {"courses": courses, "anchor_monday": ""}


def parse_syllabus_document(
    file_bytes: bytes,
    filename: str,
    ds=None,
    cfg: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Parse syllabus upload (PDF or DOCX) into structured curriculum JSON."""
    text = ""
    low_name = filename.lower()

    if low_name.endswith(".docx"):
        try:
            import docx
            doc = docx.Document(io.BytesIO(file_bytes))
            text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        except Exception as e:
            print(f"[syllabus] docx parse note: {e}")
    elif low_name.endswith(".pdf"):
        try:
            import pypdf
            reader = pypdf.PdfReader(io.BytesIO(file_bytes))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception:
            pass

    # If text is empty or PDF is scanned image, run OCR
    if not text.strip():
        from ocr import OCRAdapter
        ocr = OCRAdapter(cfg)
        text = ocr.extract_text(file_bytes)

    if not text.strip():
        return {"course": filename, "chapters": [], "error": "Could not extract text from syllabus"}

    prompt = (
        "You are an academic curriculum syllabus parsing expert for Indian universities (CBSE/ICSE/AICTE).\n"
        "Extract the structured syllabus from the provided document text.\n"
        "Output strict JSON with NO markdown formatting:\n"
        '{"course": "Course Title", "overview": "Course introduction", "credits_hint": "Credits and hours", '
        '"textbooks": ["Textbook titles with authors"], '
        '"chapters": [{"title": "Unit/Chapter Title", "topics": ["Topic 1", "Topic 2"], "exam_points": ["Key exam topics"]}], '
        '"key_formulas": ["Core theorems or formulas"]}'
    )

    if ds and hasattr(ds, "chat"):
        try:
            out = ds.chat(prompt, text[:40000])
            if isinstance(out, dict) and "chapters" in out:
                return out
        except Exception as e:
            print(f"[syllabus] LLM structuring error: {e}")

    return {
        "course": os.path.splitext(filename)[0],
        "overview": text[:300].strip(),
        "credits_hint": "4 Credits",
        "textbooks": [],
        "chapters": [{"title": "Overview", "topics": [t.strip() for t in text.splitlines()[:5] if t.strip()], "exam_points": []}],
        "key_formulas": [],
    }


def _clean_result(courses: List[Any], anchor: str) -> Dict[str, Any]:
    clean = []
    for c in courses:
        if not isinstance(c, dict) or not str(c.get("name", "")).strip():
            continue
        try:
            day = int(c.get("day", 1))
        except (TypeError, ValueError):
            day = 1
        day = max(1, min(7, day))

        clean.append({
            "name": str(c.get("name", "")).strip(),
            "day": day,
            "start": str(c.get("start", "09:00")).strip(),
            "end": str(c.get("end", "09:55")).strip(),
            "location": str(c.get("location", "")).strip(),
            "room": str(c.get("room", "")).strip(),
            "teacher": str(c.get("teacher", "")).strip(),
            "credits": str(c.get("credits", "")).strip(),
            "weeks": list(c.get("weeks") or range(1, 17)),
        })
    return {"courses": clean, "anchor_monday": anchor}
