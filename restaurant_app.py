"""Small serverless entrypoint for Vercel; local Chroma app remains in api.py."""
import csv
import json
import logging
import os
import re
import time
from pathlib import Path
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

BASE_DIR = Path(__file__).resolve().parent
CSV_NAMES = ("realistic_restaurant_reviews.csv", "yelp_restaurant_reviews.csv")
CHAT_MODEL = "gemini-flash-latest"
records = None
metrics = {"requests": 0, "errors": 0, "total_latency_ms": 0, "last_latency_ms": None}
logger = logging.getLogger(__name__)

STOP_WORDS = {
    "a", "an", "and", "are", "at", "be", "best", "can", "could", "do", "does",
    "find", "food", "for", "from", "give", "good", "great", "i", "in", "is", "it",
    "me", "of", "on", "or", "please", "restaurant", "restaurants", "review", "reviews",
    "show", "some", "tell", "that", "the", "there", "to", "what", "which", "where",
    "who", "with", "would", "you",
}
WORD_RE = re.compile(r"[a-z0-9]+", re.I)
RECOMMEND_RE = re.compile(
    r"\b(recommend|where should i (?:eat|go)|where can i eat|where to eat|restaurants? near|"
    r"suggest|which restaurants?|best restaurants?)\b", re.I,
)
EXAMPLE_RE = re.compile(
    r"\b(show|give|list|quote|cite|display)\b.{0,40}\b(reviews?|examples?|quotes?)\b|"
    r"\b(which|what) reviews?\b|\bactual reviews?\b", re.I,
)
ANALYTICS_RE = re.compile(
    r"\b(average|avg|mean|distribution|count|number of|how many|rating counts?)\b", re.I,
)


def _records():
    global records
    if records is None:
        loaded = []
        for filename in CSV_NAMES:
            path = BASE_DIR / filename
            with path.open(newline="", encoding="utf-8-sig") as stream:
                for row in csv.DictReader(stream):
                    row["source_file"] = filename
                    loaded.append(row)
        records = loaded
    return records


def _key():
    value = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    return value if value and not value.startswith("replace_with_") else None


def _rating(row):
    value = row.get("Rating") or row.get("stars_review")
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _search(question, limit=24, restaurants_only=False):
    terms = {word.casefold() for word in WORD_RE.findall(question) if word.casefold() not in STOP_WORDS}
    scored = []
    for row in _records():
        if restaurants_only and not row.get("name"):
            continue
        searchable = " ".join(str(value) for key, value in row.items() if key != "source_file").casefold()
        score = sum(1 for term in terms if term in searchable)
        if score:
            scored.append((score, row))
    scored.sort(
        key=lambda item: (
            item[0],
            float(item[1].get("stars_business") or 0) if item[1].get("stars_business") else 0,
            int(item[1].get("review_count") or 0) if str(item[1].get("review_count") or "").isdigit() else 0,
        ),
        reverse=True,
    )
    found = []
    seen = set()
    for _, row in scored:
        if restaurants_only:
            key = (row.get("name", "").casefold(), row.get("city", "").casefold(), row.get("state", "").casefold())
            if key in seen:
                continue
            seen.add(key)
        found.append(row)
        if len(found) >= limit:
            break
    return found


def _analytics(question):
    rows = _records()
    ratings = [value for row in rows if (value := _rating(row)) is not None]
    counts = {}
    for value in ratings:
        label = str(int(value)) if value.is_integer() else str(value)
        counts[label] = counts.get(label, 0) + 1
    businesses = {row.get("name", "").strip().casefold() for row in rows if row.get("name", "").strip()}
    answer = f"The included datasets contain {len(ratings)} review rows with valid ratings."
    if ratings:
        answer += f" The average rating is {sum(ratings) / len(ratings):.2f}/5. Rating counts: {counts}."
    if "restaurant" in question.casefold():
        answer = f"The Yelp dataset contains {len(businesses)} distinct restaurants. " + answer
    return answer


def _source(row):
    return {
        "content": row.get("Review") or row.get("text") or "",
        "metadata": {
            "Rating": row.get("Rating") or row.get("stars_review"),
            "Title": row.get("Title") or row.get("name") or "Review",
            "Review": row.get("Review") or row.get("text") or "",
            "Date": row.get("Date") or row.get("date"),
            "name": row.get("name"),
            "city": row.get("city"),
            "state": row.get("state"),
            "categories": row.get("categories"),
            "stars_business": row.get("stars_business"),
            "review_count": row.get("review_count"),
        },
    }


def _fallback(question, rows, recommend):
    if not rows:
        return "I couldn’t find matching information in the included restaurant reviews."
    if recommend:
        lines = [
            f"• {row.get('name', 'Restaurant')} — {row.get('city', '')}, {row.get('state', '')}; "
            f"{row.get('categories', 'categories unavailable')}; {row.get('stars_business', '—')} stars "
            f"from {row.get('review_count', '—')} Yelp reviews."
            for row in rows[:7]
        ]
        return "Based on historical Yelp reviews, here are matching restaurants:\n" + "\n".join(lines)
    excerpts = [str(row.get("Review") or row.get("text") or "").strip() for row in rows[:3]]
    return "Relevant review excerpts:\n" + "\n".join(f"• {excerpt}" for excerpt in excerpts if excerpt)


def _gemini(question, rows, recommend):
    key = _key()
    if not key:
        return None
    evidence = []
    for row in rows[:12]:
        if recommend:
            evidence.append(
                f"Business: {row.get('name')}; city/state: {row.get('city')}, {row.get('state')}; "
                f"categories: {row.get('categories')}; business rating: {row.get('stars_business')}; "
                f"review count: {row.get('review_count')}; review: {row.get('text', '')}"
            )
        else:
            evidence.append(
                f"Rating: {row.get('Rating') or row.get('stars_review')}; "
                f"Review: {row.get('Review') or row.get('text')}"
            )
    evidence_text = "\n".join(evidence)
    prompt = (
        "Answer the user using only the restaurant evidence below. Do not invent facts. "
        "For recommendations, match the stated cuisine, place, and preferences, include business name, "
        "location, categories, rating and review count where present, and say Yelp data is historical. "
        "For review questions, summarize evidence briefly.\n\n"
        f"Evidence:\n{evidence_text}\n\nQuestion: {question}"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{quote(CHAT_MODEL, safe='')}:generateContent?key={quote(key, safe='')}"
    request = Request(
        url,
        data=json.dumps({"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.2, "maxOutputTokens": 500}}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=45) as response:
            payload = json.loads(response.read())
        return "".join(part.get("text", "") for part in payload["candidates"][0]["content"]["parts"])
    except (URLError, TimeoutError, KeyError, IndexError, json.JSONDecodeError):
        logger.exception("Gemini request failed; using grounded retrieval fallback")
        return None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)

    @field_validator("question", mode="before")
    @classmethod
    def trim_question(cls, value):
        return value.strip() if isinstance(value, str) else value


app = FastAPI(title="Restaurant Review Agent")


@app.get("/health")
def health():
    return {
        "status": "ok",
        "documents": len(_records()),
        "embedding_model": "keyword overlap retrieval (Vercel lightweight mode)",
        "chat_model": CHAT_MODEL,
        "llm_configured": _key() is not None,
        "review_submissions_enabled": False,
        "agent_tools": ["restaurant_search", "review_search", "review_analytics"],
    }


@app.get("/metrics")
def get_metrics():
    result = dict(metrics)
    result["average_latency_ms"] = round(result["total_latency_ms"] / result["requests"], 1) if result["requests"] else 0
    return result


@app.post("/reviews", status_code=201)
def submit_review():
    raise HTTPException(status_code=501, detail="Review submission is disabled on the serverless demo because Vercel does not provide persistent local storage.")


def _event(payload):
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@app.post("/chat")
def chat(request: ChatRequest):
    question = request.question

    def events():
        started = time.perf_counter()
        failed = False
        try:
            analytics = bool(ANALYTICS_RE.search(question))
            recommend = bool(RECOMMEND_RE.search(question))
            examples = bool(EXAMPLE_RE.search(question))
            if analytics:
                yield _event({"type": "route", "tool": "review_analytics", "label": "Calculating review statistics"})
                answer = _analytics(question)
                yield _event({"type": "token", "text": answer})
            else:
                yield _event({"type": "route", "tool": "restaurant_search" if recommend else "review_search", "label": "Finding matching restaurants" if recommend else "Searching review evidence"})
                rows = _search(question, limit=7 if recommend or examples else 12, restaurants_only=recommend)
                if recommend or examples:
                    yield _event({"type": "sources", "sources": [_source(row) for row in rows]})
                answer = _gemini(question, rows, recommend) or _fallback(question, rows, recommend)
                yield _event({"type": "token", "text": answer})
            yield _event({"type": "done"})
        except Exception:
            failed = True
            logger.exception("Serverless agent request failed")
            yield _event({"type": "error", "message": "I couldn’t search the restaurant reviews. Please try again."})
        finally:
            elapsed = round((time.perf_counter() - started) * 1000)
            metrics["requests"] += 1
            metrics["errors"] += int(failed)
            metrics["total_latency_ms"] += elapsed
            metrics["last_latency_ms"] = elapsed

    return StreamingResponse(events(), media_type="text/event-stream")


app.mount("/", StaticFiles(directory=str(BASE_DIR / "static"), html=True), name="static")
