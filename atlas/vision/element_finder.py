from __future__ import annotations

from atlas.vision.models import (
    AccessibilityElement,
    ElementCandidate,
    ElementQuery,
    ScreenScene,
    TextBlock,
)

MIN_CONFIDENT_CANDIDATE = 0.75


def find_element_candidates(
    scene: ScreenScene,
    query: ElementQuery,
    *,
    min_confidence: float = MIN_CONFIDENT_CANDIDATE,
) -> tuple[ElementCandidate, ...]:
    if not query.has_targeting:
        return ()

    scored: list[tuple[int, ElementCandidate]] = []
    for index, element in enumerate(scene.accessibility_elements):
        candidate = _candidate_from_accessibility_element(element, query)
        if candidate is not None and candidate.confidence >= min_confidence:
            scored.append((index, candidate))

    offset = len(scored)
    for index, text_block in enumerate(scene.text_blocks):
        candidate = _candidate_from_text_block(text_block, query)
        if candidate is not None and candidate.confidence >= min_confidence:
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


def _candidate_from_accessibility_element(
    element: AccessibilityElement,
    query: ElementQuery,
) -> ElementCandidate | None:
    role_matches = _role_matches(element.role, query.role)
    if query.role and not role_matches:
        return None

    text_score, label = _best_text_score(query.query, element.searchable_text())
    if query.query and text_score <= 0:
        return None

    if query.query and query.role:
        confidence = min(1.0, text_score + 0.01)
    elif query.query:
        confidence = text_score
    elif query.role:
        confidence = 0.84
        label = element.name or element.value
    else:
        return None

    return ElementCandidate(
        query=query.query or query.role,
        role=element.role,
        confidence=confidence,
        source="accessibility",
        bounds=element.bounds,
        label=label,
        element_id=element.element_id,
    )


def _candidate_from_text_block(
    text_block: TextBlock,
    query: ElementQuery,
) -> ElementCandidate | None:
    if query.role and not _role_matches("text", query.role):
        return None

    text_score, label = _best_text_score(query.query, (text_block.text,))
    if query.query and text_score <= 0:
        return None
    if query.query:
        confidence = min(0.92, text_score - 0.07 if text_score >= 0.99 else text_score)
    elif query.role:
        confidence = 0.80
        label = text_block.text
    else:
        return None

    return ElementCandidate(
        query=query.query or query.role,
        role="text",
        confidence=max(0.0, confidence),
        source="ocr",
        bounds=text_block.bounds,
        label=label,
    )


def _best_text_score(query: str, values: tuple[str, ...]) -> tuple[float, str]:
    normalized_query = _normalize(query)
    if not normalized_query:
        return 0.0, ""

    best_score = 0.0
    best_label = ""
    for value in values:
        normalized_value = _normalize(value)
        if not normalized_value:
            continue
        if normalized_value == normalized_query:
            score = 0.99
        elif normalized_query in normalized_value or normalized_value in normalized_query:
            score = 0.82
        else:
            score = 0.0
        if score > best_score:
            best_score = score
            best_label = value
    return best_score, best_label


def _role_matches(role: str, requested_role: str) -> bool:
    requested = _normalize(requested_role)
    if not requested:
        return False
    return _normalize(role) == requested


def _normalize(value: str) -> str:
    return " ".join(value.strip().casefold().split())
