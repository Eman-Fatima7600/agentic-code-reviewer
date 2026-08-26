import json
import os
import re

from google import genai

from agents.prompts import (
    BUG_AGENT_PROMPT,
    FINAL_AGENT_PROMPT,
    QUALITY_AGENT_PROMPT,
    SECURITY_AGENT_PROMPT,
    build_code_prompt,
    build_final_prompt,
)

REQUIRED_KEYS = (
    "overall_score",
    "summary",
    "bugs",
    "security_issues",
    "quality_issues",
    "suggestions",
)

LIST_KEYS = (
    "bugs",
    "security_issues",
    "quality_issues",
    "suggestions",
)

SPECIALIST_KEYS = ("findings", "suggestions")


class ReviewError(Exception):
    """Raised when the review cannot be completed."""


def review_code(language: str, code: str) -> dict:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ReviewError("GEMINI_API_KEY is not set.")

    model_name = os.getenv("GEMINI_MODEL", "gemini-3.7-flash")
    client = genai.Client(api_key=api_key)
    code_prompt = build_code_prompt(language, code)

    bug_review = _run_specialist(client, model_name, BUG_AGENT_PROMPT, code_prompt, "bug")
    security_review = _run_specialist(
        client, model_name, SECURITY_AGENT_PROMPT, code_prompt, "security"
    )
    quality_review = _run_specialist(
        client, model_name, QUALITY_AGENT_PROMPT, code_prompt, "quality"
    )

    if all(review.get("error") for review in (bug_review, security_review, quality_review)):
        raise ReviewError("All specialist review agents failed.")

    specialist_reviews = {
        "bugs": bug_review,
        "security": security_review,
        "quality": quality_review,
    }

    try:
        final_content = _call_gemini(
            client,
            model_name,
            FINAL_AGENT_PROMPT,
            build_final_prompt(language, code, specialist_reviews),
        )
        return _parse_final_review(final_content)
    except ReviewError:
        return _fallback_review(bug_review, security_review, quality_review)


def _run_specialist(
    client: genai.Client,
    model_name: str,
    system_prompt: str,
    user_prompt: str,
    agent_name: str,
) -> dict:
    try:
        content = _call_gemini(client, model_name, system_prompt, user_prompt)
        return _parse_specialist_review(content)
    except Exception as exc:
        return {
            "findings": [],
            "suggestions": [],
            "error": f"{agent_name} agent failed: {exc}",
        }


def _call_gemini(
    client: genai.Client,
    model_name: str,
    system_instruction: str,
    contents: str,
) -> str:
    try:
        response = client.models.generate_content(
            model=model_name,
            contents=contents,
            config={
                "system_instruction": system_instruction,
                "temperature": 0.2,
                "response_mime_type": "application/json",
            },
        )
        content = response.text
    except Exception as exc:
        raise ReviewError(f"LLM request failed: {exc}") from exc

    if not content:
        raise ReviewError("LLM returned an empty response.")
    return content


def _parse_specialist_review(content: str) -> dict:
    data = _loads_json_object(content)
    review = {}
    for key in SPECIALIST_KEYS:
        items = data.get(key, [])
        if not isinstance(items, list):
            raise ReviewError(f"{key} must be a list.")
        review[key] = [str(item).strip() for item in items if str(item).strip()]
    return review


def _parse_final_review(content: str) -> dict:
    data = _loads_json_object(content)

    missing = [key for key in REQUIRED_KEYS if key not in data]
    if missing:
        raise ReviewError(f"LLM response missing keys: {', '.join(missing)}")

    try:
        score = int(data["overall_score"])
    except (TypeError, ValueError) as exc:
        raise ReviewError("overall_score must be an integer.") from exc

    review = {
        "overall_score": max(0, min(100, score)),
        "summary": str(data["summary"]).strip(),
    }
    for key in LIST_KEYS:
        items = data[key]
        if not isinstance(items, list):
            raise ReviewError(f"{key} must be a list.")
        review[key] = [str(item).strip() for item in items if str(item).strip()]
    return review


def _fallback_review(bug_review: dict, security_review: dict, quality_review: dict) -> dict:
    suggestions = (
        bug_review.get("suggestions", [])
        + security_review.get("suggestions", [])
        + quality_review.get("suggestions", [])
    )
    return {
        "overall_score": 50,
        "summary": (
            "Final synthesis agent failed; returning combined specialist findings."
        ),
        "bugs": bug_review.get("findings", []),
        "security_issues": security_review.get("findings", []),
        "quality_issues": quality_review.get("findings", []),
        "suggestions": suggestions,
    }


def _loads_json_object(content: str) -> dict:
    try:
        data = json.loads(content)
    except json.JSONDecodeError:
        data = _extract_json_object(content)

    if not isinstance(data, dict):
        raise ReviewError("LLM did not return a JSON object.")
    return data


def _extract_json_object(content: str) -> dict:
    match = re.search(r"\{.*\}", content, flags=re.DOTALL)
    if not match:
        raise ReviewError("LLM response was not valid JSON.")
    try:
        return json.loads(match.group())
    except json.JSONDecodeError as exc:
        raise ReviewError("LLM response was not valid JSON.") from exc
