"""Course synthesis and practice papers from explicitly authorized inputs."""

if __package__:
    from .academic_evidence import lecture_rows
    from .summarize import summary_language
else:
    from academic_evidence import lecture_rows
    from summarize import summary_language


def course_rows(lectures):
    grouped, references, all_rows = [], {}, []
    for lecture in lectures:
        rows = []
        for index, source in enumerate(lecture["lines"], 1):
            if not isinstance(source, dict) or not isinstance(source.get("text"), str) or not source["text"].strip():
                continue
            identifier = len(all_rows) + 1
            row = {"id": identifier, "ts": source.get("ts", ""), "start": source.get("start", 0), "text": source["text"]}
            references[identifier] = {"sid": lecture["sid"], "line_id": source.get("id", index), "ts": row["ts"],
                                      "start": row["start"], "source_type": "transcript"}
            all_rows.append(row)
            rows.append(row)
        if rows:
            grouped.append((lecture, rows))
    return grouped, all_rows, references


def syllabus_text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return "\n".join(syllabus_text(item) for item in value.values())
    if isinstance(value, list):
        return "\n".join(syllabus_text(item) for item in value)
    return ""


def course_summary(lectures, supporting, title, adapter, language):
    grouped, _, references = course_rows(lectures)
    if not grouped:
        raise ValueError("No transcript to summarize")
    sections, chapters = [], []
    for lecture, rows in grouped:
        lecture_sections = adapter._summary_sections(lecture_rows(rows))
        sections.extend(lecture_sections)
        unique = {}
        for section in lecture_sections:
            for evidence in section["evidence"]:
                ref = {**references[evidence["line_id"]], "text": evidence["quote"],
                       "category": evidence["category"]}
                unique.setdefault(evidence["quote"].casefold(), ref)
        chapters.append({"title": lecture["title"], "points": [ref["text"] for ref in unique.values()],
                         "refs": list(unique.values())})
    supporting_text = "\n".join(item["text"] for item in supporting[:8])
    result = adapter._extractive_summary(sections, summary_language(language), supporting_text)
    result["summary_citations"] = [
        {**references[item["line_id"]], "text": item["quote"], "quote": item["quote"]}
        for item in result["summary_citations"]
    ]
    result.pop("evidence_sections")
    return {**result, "chapters": chapters, "source_manifest": [
        {key: value for key, value in item.items() if key != "text"} for item in supporting[:8]]}


def course_evidence(lectures, supporting):
    _, rows, references = course_rows(lectures)
    for item in supporting[:8]:
        for paragraph_number, paragraph in enumerate(item["text"].splitlines()[:256], 1):
            if not paragraph.strip():
                continue
            identifier = len(rows) + 1
            rows.append({"id": identifier, "text": paragraph})
            references[identifier] = {
                **{key: value for key, value in item.items() if key != "text"},
                "paragraph": paragraph_number,
            }
    return rows, references


def practice_paper(lectures, supporting, adapter):
    rows, references = course_evidence(lectures, supporting)
    if not rows:
        raise ValueError("No authorized source text for a practice paper")
    quiz = adapter.study(rows, "quiz", max_items=6)
    cards = adapter.study(rows, "flashcards", max_items=6)
    questions = []
    seen = set()
    for item in quiz["quiz"]:
        labels = [f"{chr(65 + index)}. {option}" for index, option in enumerate(item["options"])]
        questions.append({"id": item["id"], "type": "Multiple Choice", "point": item["topic"],
                          "question": item["question"] + "\n" + "\n".join(labels),
                          "answer": item["options"][item["answer"]], "why": item["why"],
                          "difficulty": item["difficulty"], "marks": 1,
                          "source": {**references[item["line_id"]], "quote": item["quote"]}})
        seen.add(" ".join(item["question"].casefold().split()).rstrip("?"))
    for item in cards["flashcards"]:
        key = " ".join(item["front"].casefold().split()).rstrip("?")
        if key in seen:
            continue
        seen.add(key)
        questions.append({"id": item["id"], "type": "Application" if item.get("type") == "application" else "Short Answer",
                          "point": item["topic"], "question": item["front"], "answer": item["back"],
                          "difficulty": item["difficulty"], "marks": 2,
                          "source": {**references[item["line_id"]], "quote": item["quote"]}})
    if not questions:
        raise ValueError("No grounded practice questions passed validation")
    return {"questions": questions, "practice_only": True,
            "generation": {"quiz": quiz["generation"], "short_answer": cards["generation"]}}
