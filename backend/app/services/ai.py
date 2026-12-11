import json
import logging
import re

import httpx

from app.core.config import settings
from app.schemas import (
    CaptionRequest,
    CaptionResponse,
    ClassificationRequest,
    ClassificationResponse,
    IdeaRequest,
    IdeaResponse,
)

logger = logging.getLogger(__name__)

CLASSIFICATION_RULES: dict[str, tuple[tuple[str, float], ...]] = {
    "Food": (
        ("recipes", 3.4), ("recipe", 3.2), ("breakfast", 2.4), ("cooking", 2.8),
        ("baking", 2.6), ("lunch", 2.1), ("dinner", 2.1), ("meal prep", 2.4),
        ("meal", 1.8), ("snack", 1.8), ("ingredients", 1.7), ("ingredient", 1.6),
        ("cook", 1.8), ("bake", 1.8), ("restaurant", 2.0), ("kitchen", 1.4),
        ("healthy", 0.3),
    ),
    "Travel": (
        ("travel", 2.8), ("vacation", 2.7), ("itinerary", 2.7), ("trip", 2.5),
        ("road trip", 3.0), ("destination", 2.1), ("journey", 1.8), ("hotel", 2.1),
        ("flight", 2.0), ("beach", 1.8), ("city", 1.2), ("tour", 1.4),
        ("hiking", 1.8), ("hike", 1.8), ("weekend", 0.25),
    ),
    "Adventure": (
        ("adventure", 2.3), ("hiking", 3.0), ("hike", 2.8), ("trail", 2.5),
        ("trekking", 2.9), ("camping", 2.6), ("backpacking", 2.8),
        ("climbing", 2.2), ("mountain", 1.7), ("outdoors", 1.6),
    ),
    "Lifestyle": (
        ("lifestyle", 2.1), ("self-care", 2.0), ("self care", 2.0), ("routine", 0.55),
        ("morning", 0.25), ("daily", 0.7), ("home", 1.3), ("minimalism", 1.8),
        ("productivity", 1.1), ("parenting", 1.8), ("family", 1.3),
        ("decor", 1.8), ("organization", 1.0), ("healthy", 0.3),
    ),
    "Education": (
        ("tutorial", 2.5), ("tutorials", 2.5), ("lesson", 2.3), ("learn", 2.3),
        ("learning", 2.2), ("beginner", 1.4), ("explained", 2.3), ("explain", 2.1),
        ("how to", 2.1), ("teach", 2.0), ("course", 2.0), ("guide", 1.35),
        ("educational", 2.0), ("tips", 0.9), ("programming", 0.55), ("coding", 0.45),
    ),
    "Fitness": (
        ("fitness", 3.0), ("workout", 3.3), ("exercise", 2.7), ("training", 2.5),
        ("gym", 2.5), ("strength", 2.0), ("running", 2.2), ("run", 1.8),
        ("yoga", 2.2), ("weightlifting", 2.6), ("health", 0.7), ("routine", 0.3),
        ("healthy", 0.3),
    ),
    "Technology": (
        ("python", 3.0), ("programming", 3.0), ("coding", 2.8), ("javascript", 3.0),
        ("technology", 2.5), ("software", 2.3), ("machine learning", 3.1),
        ("artificial intelligence", 2.8), ("AI", 2.2), ("cybersecurity", 2.5),
        ("developer", 2.0), ("computer", 1.8), ("gadget", 2.0), ("app", 1.8),
        ("tech", 1.7), ("code", 1.7),
    ),
    "Entertainment": (
        ("comedy", 2.6), ("funny", 2.2), ("skit", 3.0), ("prank", 2.5),
        ("dance", 2.0), ("music", 2.1), ("movie", 2.2), ("film", 1.2),
        ("gaming", 2.8), ("video game", 2.8), ("reaction", 1.7),
    ),
    "Business": (
        ("business", 2.7), ("startup", 2.8), ("marketing", 2.7), ("sales", 2.2),
        ("brand", 2.1), ("entrepreneur", 2.8), ("small business", 3.0),
        ("finance", 2.0), ("career", 1.3), ("ecommerce", 2.4),
    ),
    "Beauty": (
        ("beauty", 2.8), ("skincare", 3.0), ("makeup", 2.8), ("haircare", 2.6),
        ("fashion", 2.1), ("outfit", 1.9), ("style", 0.8), ("hair", 1.4),
    ),
}

CLASSIFICATION_CONFIDENCE_THRESHOLD = 0.68


def _mock_caption(request: CaptionRequest) -> CaptionResponse:
    title = request.title.strip()
    safe_words = [part.strip(".,!?;:#") for part in title.split() if len(part.strip(".,!?;:#")) > 3]
    tags = list(dict.fromkeys(["#ReelGenius", "#CreatorTips", *[f"#{w.title()}" for w in safe_words[:4]]]))
    caption = f"A fresh take on {title.lower()}."
    if request.call_to_action == "soft":
        caption += "\n\nSave this for later and share it with someone who would love it."
    elif request.call_to_action == "direct":
        caption += "\n\nFollow for more ideas like this."
    return CaptionResponse(
        caption=caption,
        hashtags=tags[:8] if request.include_hashtags else [],
        title_suggestion=f"{title}: a moment worth sharing",
        summary=(request.description or f"A short video about {title}.")[:280] if request.include_summary else "",
        language=request.language,
        mode="mock",
    )


def generate_caption(request: CaptionRequest) -> CaptionResponse:
    if not settings.openai_api_key:
        if settings.environment == "production":
            raise RuntimeError("AI caption generation is not configured; add OPENAI_API_KEY")
        return _mock_caption(request)
    prompt = {
        "title": request.title,
        "description": request.description,
        "platform": request.platform,
        "tone": request.tone,
        "language": request.language,
        "include_summary": request.include_summary,
        "include_hashtags": request.include_hashtags,
        "call_to_action": request.call_to_action,
    }
    system = (
        "You write original social media content. Return only valid JSON with keys caption, hashtags "
        "(array of strings including #), title_suggestion, summary. Do not invent claims or imply "
        "rights to third-party media. Follow the requested hashtag and call-to-action settings. Keep Instagram captions under 2200 characters."
    )
    try:
        response = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": settings.openai_model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": json.dumps(prompt)}],
                "response_format": {"type": "json_object"},
                "temperature": 0.8,
            },
            timeout=30,
        )
        response.raise_for_status()
        payload = json.loads(response.json()["choices"][0]["message"]["content"])
        return CaptionResponse(**payload, language=request.language, mode="live")
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        logger.exception("AI caption generation failed")
        raise RuntimeError("AI provider could not generate this caption") from exc


def generate_ideas(request: IdeaRequest) -> IdeaResponse:
    if not settings.openai_api_key:
        if settings.environment == "production":
            raise RuntimeError("AI idea generation is not configured; add OPENAI_API_KEY")
        topic = request.topic.strip()
        return IdeaResponse(
            ideas=[
                f"A 15-second behind-the-scenes moment about {topic}",
                f"Three small details people miss when they first discover {topic}",
                f"A before-and-after story showing how your {topic} came together",
            ], platform=request.platform, language=request.language, mode="mock",
        )
    try:
        response = httpx.post("https://api.openai.com/v1/chat/completions", headers={
            "Authorization": f"Bearer {settings.openai_api_key}",
        }, json={
            "model": settings.openai_model,
            "messages": [
                {"role": "system", "content": "Return JSON with an ideas array of exactly three original short-form video ideas. Do not suggest copying another creator's media."},
                {"role": "user", "content": json.dumps({
                    "topic": request.topic,
                    "platform": request.platform,
                    "language": request.language,
                })},
            ], "response_format": {"type": "json_object"}, "temperature": 0.9,
        }, timeout=30)
        response.raise_for_status()
        data = json.loads(response.json()["choices"][0]["message"]["content"])
        return IdeaResponse(ideas=data["ideas"][:3], platform=request.platform, language=request.language, mode="live")
    except (httpx.HTTPError, KeyError, ValueError, TypeError) as exc:
        logger.exception("AI idea generation failed")
        raise RuntimeError("AI provider could not suggest content ideas") from exc


def classify_content(request: ClassificationRequest) -> ClassificationResponse:
    title = request.title.casefold()
    description = (request.description or "").casefold()
    scores = {category: 0.0 for category in CLASSIFICATION_RULES}
    title_scores = {category: 0.0 for category in CLASSIFICATION_RULES}
    description_scores = {category: 0.0 for category in CLASSIFICATION_RULES}
    keyword_weights: dict[str, float] = {}

    for category, terms in CLASSIFICATION_RULES.items():
        for term, weight in terms:
            pattern = rf"(?<!\w){re.escape(term.casefold())}(?!\w)"
            if re.search(pattern, title):
                weighted_score = weight * 1.35
                scores[category] += weighted_score
                title_scores[category] += weighted_score
                keyword_weights[term] = max(keyword_weights.get(term, 0.0), weighted_score)
            if description and re.search(pattern, description):
                scores[category] += weight
                description_scores[category] += weight
                keyword_weights[term] = max(keyword_weights.get(term, 0.0), weight)

    def combined_scores(source_scores: dict[str, float]) -> dict[str, float]:
        combined = {
            category: score for category, score in source_scores.items()
            if category not in {"Adventure"}
        }
        if source_scores["Travel"] >= 0.8 and source_scores["Adventure"] >= 1.0:
            combined["Travel / Adventure"] = source_scores["Travel"] + source_scores["Adventure"]
        if source_scores["Education"] >= 1.0 and source_scores["Technology"] >= 1.4:
            combined["Education / Technology"] = source_scores["Education"] + source_scores["Technology"]
        return combined

    ranked = sorted(combined_scores(scores).items(), key=lambda item: item[1], reverse=True)
    if not ranked or ranked[0][1] <= 0:
        return ClassificationResponse(
            category="Unclear", confidence=0.2, keywords=[], mode="mock",
            is_confident=False, alternatives=["Lifestyle", "Entertainment", "Business"],
        )

    category, top_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0
    margin = max(0.0, (top_score - second_score) / max(top_score, 1.0))
    evidence_strength = min(top_score / 5.0, 1.0)

    category_parts = category.split(" / ")
    title_signal = any(title_scores.get(part, 0.0) > 0 for part in category_parts)
    description_signal = any(description_scores.get(part, 0.0) > 0 for part in category_parts)
    title_ranked = sorted(combined_scores(title_scores).items(), key=lambda item: item[1], reverse=True)
    description_ranked = sorted(combined_scores(description_scores).items(), key=lambda item: item[1], reverse=True)
    conflicting_context = (
        bool(title_ranked and description_ranked)
        and title_ranked[0][0] != description_ranked[0][0]
        and title_ranked[0][1] >= 1.5
        and description_ranked[0][1] >= 1.5
    )
    confidence = 0.18 + 0.50 * evidence_strength + 0.22 * margin
    if title_signal and description_signal:
        confidence += 0.06
    if conflicting_context:
        confidence -= 0.18
    confidence = round(max(0.18, min(confidence, 0.96)), 2)
    is_confident = confidence >= CLASSIFICATION_CONFIDENCE_THRESHOLD

    alternatives = []
    if not is_confident:
        excluded = set(category_parts)
        alternatives = [
            candidate for candidate, score in ranked[1:]
            if candidate not in excluded and score > 0
        ][:3]
        for candidate in ("Food", "Travel", "Lifestyle", "Education", "Fitness", "Technology", "Entertainment", "Business"):
            if len(alternatives) >= 3:
                break
            if candidate not in excluded and candidate not in alternatives:
                alternatives.append(candidate)

    keywords = sorted(keyword_weights, key=keyword_weights.get, reverse=True)[:5]
    return ClassificationResponse(
        category=category,
        confidence=confidence,
        keywords=keywords,
        mode="mock",
        is_confident=is_confident,
        alternatives=alternatives,
    )
