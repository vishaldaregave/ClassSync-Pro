# -*- coding: utf-8 -*-
"""Generate and store standard university course syllabi.

Saved to records/syllabus/*.json as a reference skeleton for course organization.
Supports Indian standard university curricula (AICTE/UGC/CBSE).
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional


def generate_syllabus(name: str, ds: Any) -> Dict[str, Any]:
    sys_prompt = (
        f"You are a university curriculum syllabus expert for Indian universities (AICTE/UGC standards). "
        f"Provide the standard syllabus for the course '{name}'. Output strict JSON with NO markdown code fences:\n"
        '{"course": "Course Name", "overview": "Course introduction (2-3 sentences)", '
        '"credits_hint": "Typical credits/hours, e.g. 4 credits, 60 hours", '
        '"textbooks": ["Standard textbooks (title + authors/edition)"], '
        '"chapters": [{"title": "Unit/Chapter Title", "topics": ["Key concepts..."], "exam_points": ["Common exam questions/topics..."]}], '
        '"key_formulas": ["Core formulas or theorems throughout the course (empty array for humanities courses)"]}.\n'
        "chapters should cover a full semester's curriculum in instructional order (4-8 units, 3-8 topics per unit). "
        "Output strict JSON only, no commentary."
    )
    out = ds.chat(sys_prompt, f"Course: {name}") if hasattr(ds, "chat") else ds._chat(sys_prompt, f"Course: {name}")
    if isinstance(out, dict):
        out["source"] = "standard"
    return out


def official_syllabus(name: str, ds: Any) -> Dict[str, Any]:
    """Generate syllabus following standard AICTE/UGC model curriculum standards."""
    sys_prompt = (
        f"You are an academic curriculum designer for '{name}' following AICTE / UGC model curriculum guidelines. "
        "Provide the syllabus strictly based on national curriculum standards. Output strict JSON with NO markdown code fences:\n"
        '{"course": "Course Name", "overview": "Course introduction (2-3 sentences)", '
        '"credits_hint": "Official credits/hours", '
        '"textbooks": ["Standard textbook references"], '
        '"chapters": [{"title": "Unit Title", "topics": ["Topics..."], "exam_points": ["Exam points..."]}], '
        '"key_formulas": []}.\n'
        "chapters must cover the full course structure in unit order. Output strict JSON only."
    )
    out = ds.chat(sys_prompt, f"Course: {name}") if hasattr(ds, "chat") else ds._chat(sys_prompt, f"Course: {name}")
    if isinstance(out, dict):
        out["source"] = "official"
    return out


# Common foundational Indian university & engineering courses
OFFICIAL_COURSES = [
    "Engineering Mathematics I",
    "Engineering Mathematics II",
    "Applied Physics",
    "Engineering Chemistry",
    "Basic Electrical Engineering",
    "Programming for Problem Solving",
    "Environmental Studies",
    "Constitution of India",
]

BASIC_COURSES = [
    "Engineering Mathematics I",
    "Engineering Mathematics II",
    "Linear Algebra and Calculus",
    "Differential Equations and Transform Calculus",
    "Applied Physics",
    "Engineering Chemistry",
    "Basic Electrical Engineering",
    "Programming for Problem Solving",
    "Data Structures and Algorithms",
    "Digital Logic Design",
    "Discrete Mathematics",
    "Object Oriented Programming",
    "Computer Organization and Architecture",
    "Operating Systems",
    "Database Management Systems",
    "Design and Analysis of Algorithms",
    "Theory of Computation",
    "Computer Networks",
    "Signals and Systems",
    "Microprocessors and Microcontrollers",
    "Control Systems",
    "Analog and Digital Electronics",
    "Environmental Studies",
    "Professional Ethics and Human Values",
]


def syllabus_dir(records_root: str) -> str:
    d = os.path.join(records_root, "syllabus")
    os.makedirs(d, exist_ok=True)
    return d


def syllabus_path(records_root: str, name: str) -> str:
    safe = re.sub(r'[\\/:*?"<>|]', "_", name)
    return os.path.join(syllabus_dir(records_root), f"{safe}.json")


def load_syllabus(records_root: str, name: str) -> Optional[Dict[str, Any]]:
    p = syllabus_path(records_root, name)
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def save_syllabus(records_root: str, name: str, data: Dict[str, Any]) -> None:
    with open(syllabus_path(records_root, name), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
