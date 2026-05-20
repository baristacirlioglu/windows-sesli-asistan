from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any

from atlas.vision.models import (
    AccessibilityElement,
    ElementCandidate,
    ElementQuery,
    ScreenScene,
    TextBlock,
)

MIN_CONFIDENT_CANDIDATE = 0.75
AMBIGUITY_CONFIDENCE_MARGIN = 0.04
DISABLED_ELEMENT_CONFIDENCE_PENALTY = 0.30
FOCUSED_ELEMENT_CONFIDENCE_BONUS = 0.02


def find_element_candidates(
    scene: ScreenScene,
    query: ElementQuery,
    *,
    min_confidence: float = MIN_CONFIDENT_CANDIDATE,
) -> tuple[ElementCandidate, ...]:
    return tuple(
        candidate
        for candidate in score_element_candidates(scene, query)
        if candidate.confidence >= min_confidence
    )


def build_candidate_search_payload(
    *,
    scene: ScreenScene,
    element_query: ElementQuery,
    max_candidates: int,
) -> dict[str, Any]:
    if not element_query.has_targeting:
        return {
            "attempted": False,
            "query": "",
            "role": "",
            "limit": max_candidates,
            "target_found": False,
            "ambiguous": False,
            "top_confidence": 0.0,
            "reason": "not_requested",
            "result_type": "not_requested",
            "min_confidence": MIN_CONFIDENT_CANDIDATE,
            "ambiguity_margin": AMBIGUITY_CONFIDENCE_MARGIN,
            "candidate_count": 0,
            "returned_candidate_count": 0,
            "candidates": [],
        }

    bounded_query = ElementQuery(
        query=element_query.query,
        role=element_query.role,
        limit=min(max_candidates, element_query.limit),
    )
    scoring_query = ElementQuery(
        query=bounded_query.query,
        role=bounded_query.role,
        limit=max(bounded_query.limit, 2),
    )
    scored_candidates = score_element_candidates(scene, scoring_query)
    returned_candidates = scored_candidates[: bounded_query.limit]
    top_confidence = scored_candidates[0].confidence if scored_candidates else 0.0
    ambiguous = _is_ambiguous(scored_candidates)
    target_found = (
        bool(scored_candidates)
        and top_confidence >= MIN_CONFIDENT_CANDIDATE
        and not ambiguous
    )
    reason = _candidate_search_reason(
        candidate_count=len(scored_candidates),
        top_confidence=top_confidence,
        ambiguous=ambiguous,
        target_found=target_found,
    )
    return {
        "attempted": True,
        "query": bounded_query.query,
        "role": bounded_query.role,
        "limit": bounded_query.limit,
        "target_found": target_found,
        "ambiguous": ambiguous,
        "top_confidence": top_confidence,
        "reason": reason,
        "result_type": reason,
        "min_confidence": MIN_CONFIDENT_CANDIDATE,
        "ambiguity_margin": AMBIGUITY_CONFIDENCE_MARGIN,
        "candidate_count": len(scored_candidates),
        "returned_candidate_count": len(returned_candidates),
        "candidates": [candidate.to_safe_dict() for candidate in returned_candidates],
    }


def score_element_candidates(
    scene: ScreenScene,
    query: ElementQuery,
) -> tuple[ElementCandidate, ...]:
    if not query.has_targeting:
        return ()

    scored: list[tuple[int, ElementCandidate]] = []
    for index, element in enumerate(scene.accessibility_elements):
        candidate = _candidate_from_accessibility_element(element, query)
        if candidate is not None and candidate.confidence > 0:
            scored.append((index, candidate))

    offset = len(scene.accessibility_elements)
    for index, text_block in enumerate(scene.text_blocks):
        candidate = _candidate_from_text_block(text_block, query)
        if candidate is not None and candidate.confidence > 0:
            scored.append((offset + index, candidate))

    source_priority = {"accessibility": 0, "ocr": 1, "text": 1}
    scored.sort(
        key=lambda item: (
            -item[1].confidence,
            source_priority.get(item[1].source, 10),
            item[0],
        )
    )
    return tuple(candidate for _index, candidate in scored[: max(0, query.limit)])


def _is_ambiguous(candidates: tuple[ElementCandidate, ...]) -> bool:
    if len(candidates) < 2:
        return False
    first = candidates[0]
    second = candidates[1]
    return (
        first.confidence >= MIN_CONFIDENT_CANDIDATE
        and second.confidence >= MIN_CONFIDENT_CANDIDATE
        and (first.confidence - second.confidence) <= AMBIGUITY_CONFIDENCE_MARGIN
    )


def _candidate_search_reason(
    *,
    candidate_count: int,
    top_confidence: float,
    ambiguous: bool,
    target_found: bool,
) -> str:
    if candidate_count <= 0:
        return "no_match"
    if ambiguous:
        return "ambiguous"
    if target_found:
        return "target_found"
    if top_confidence < MIN_CONFIDENT_CANDIDATE:
        return "low_confidence"
    return "not_selected"


def _candidate_from_accessibility_element(
    element: AccessibilityElement,
    query: ElementQuery,
) -> ElementCandidate | None:
    role_matches = _role_matches(element.role, query.role)
    if query.role and not role_matches:
        return None

    text_score, label, match_type = _best_text_score(query.query, element.searchable_text())
    if query.query and text_score <= 0:
        return None

    if query.query and query.role:
        confidence = min(1.0, text_score + 0.05)
    elif query.query:
        confidence = text_score
    elif query.role:
        confidence = 0.84
        label = element.name or element.value
        match_type = "role"
    else:
        return None

    confidence = _apply_accessibility_state_modifiers(confidence, element)
    return ElementCandidate(
        query=query.query or query.role,
        role=element.role,
        confidence=confidence,
        source="accessibility",
        bounds=element.bounds,
        label=label,
        element_id=element.element_id,
        enabled=element.enabled,
        focused=element.focused,
        provider_source=element.source,
        match_type=match_type,
    )


def _candidate_from_text_block(
    text_block: TextBlock,
    query: ElementQuery,
) -> ElementCandidate | None:
    if query.role and not _role_matches("text", query.role):
        return None

    text_score, label, match_type = _best_text_score(query.query, (text_block.text,))
    if query.query and text_score <= 0:
        return None
    if query.query:
        confidence = _ocr_confidence(text_score, text_block.confidence)
    elif query.role:
        confidence = 0.80 * _bounded_confidence(text_block.confidence)
        label = text_block.text
        match_type = "role"
    else:
        return None

    return ElementCandidate(
        query=query.query or query.role,
        role="text",
        confidence=max(0.0, confidence),
        source="ocr",
        bounds=text_block.bounds,
        label=label,
        enabled=True,
        focused=False,
        provider_source=text_block.source,
        match_type=match_type,
    )


def _best_text_score(query: str, values: tuple[str, ...]) -> tuple[float, str, str]:
    normalized_query = _normalize(query)
    if not normalized_query:
        return 0.0, "", ""

    best_score = 0.0
    best_label = ""
    best_match_type = ""
    for value in values:
        stripped_value = value.strip()
        normalized_value = _normalize(value)
        if not normalized_value:
            continue
        if stripped_value == query.strip():
            score = 0.99
            match_type = "exact"
        elif normalized_value == normalized_query:
            score = 0.97
            match_type = "case_insensitive"
        elif _query_tokens_are_present(normalized_query, normalized_value):
            score = 0.86
            match_type = "token_partial"
        elif normalized_query in normalized_value or normalized_value in normalized_query:
            score = 0.82
            match_type = "partial"
        elif _query_tokens_have_prefix_match(normalized_query, normalized_value):
            score = 0.78
            match_type = "fuzzy_prefix"
        else:
            similarity = SequenceMatcher(a=normalized_query, b=normalized_value).ratio()
            if similarity >= 0.76:
                score = min(0.74, 0.58 + (similarity * 0.20))
                match_type = "fuzzy_similarity"
            elif similarity >= 0.68:
                score = min(0.70, 0.52 + (similarity * 0.20))
                match_type = "low_similarity"
            else:
                score = 0.0
                match_type = ""
        if score > best_score:
            best_score = score
            best_label = value
            best_match_type = match_type
    return best_score, best_label, best_match_type


def _role_matches(role: str, requested_role: str) -> bool:
    requested = _normalize(requested_role)
    if not requested:
        return False
    normalized_role = _normalize(role)
    if normalized_role == requested:
        return True
    role_aliases = {
        "edit": {"input", "textbox", "text box", "searchbox", "search box"},
        "button": {"control"},
        "text": {"label", "static text", "result"},
        "tab": {"page tab"},
    }
    return requested in role_aliases.get(normalized_role, set())


def _normalize(value: str) -> str:
    return " ".join(value.strip().casefold().split())


def _query_tokens_are_present(normalized_query: str, normalized_value: str) -> bool:
    query_tokens = tuple(normalized_query.split())
    value_tokens = set(normalized_value.split())
    return bool(query_tokens) and all(token in value_tokens for token in query_tokens)


def _query_tokens_have_prefix_match(normalized_query: str, normalized_value: str) -> bool:
    query_tokens = tuple(normalized_query.split())
    value_tokens = tuple(normalized_value.split())
    if not query_tokens or not value_tokens:
        return False
    for query_token in query_tokens:
        if not any(
            value_token.startswith(query_token) or query_token.startswith(value_token)
            for value_token in value_tokens
        ):
            return False
    return True


def _apply_accessibility_state_modifiers(
    confidence: float,
    element: AccessibilityElement,
) -> float:
    adjusted = confidence
    if not element.enabled:
        adjusted -= DISABLED_ELEMENT_CONFIDENCE_PENALTY
    if element.focused:
        adjusted += FOCUSED_ELEMENT_CONFIDENCE_BONUS
    return max(0.0, min(1.0, adjusted))


def _ocr_confidence(text_score: float, block_confidence: float) -> float:
    if text_score >= 0.95:
        adjusted = text_score - 0.07
    elif text_score >= 0.80:
        adjusted = text_score - 0.03
    else:
        adjusted = text_score
    return max(0.0, min(0.92, adjusted * _bounded_confidence(block_confidence)))


def _bounded_confidence(value: float) -> float:
    return max(0.0, min(1.0, float(value)))
