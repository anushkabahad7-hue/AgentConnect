import os
import re
from dataclasses import dataclass


TOKEN_PATTERN = re.compile(r"[a-z0-9]+", re.IGNORECASE)
DEFAULT_RELEVANCE_THRESHOLD = 0.25
STOP_WORDS = {"a", "an", "and", "during", "for", "in", "on", "the", "to", "with"}
EQUIVALENT_TOPICS = (
    frozenset({"offer", "offers", "discount", "discounts", "cashback", "deal", "deals", "promotion", "promotions", "coupon", "coupons", "reward", "rewards"}),
    frozenset({"payment", "payments", "upi", "transaction", "transactions", "wallet", "wallets"}),
    frozenset({"bank", "banks", "banking", "finance", "financial"}),
    frozenset({"car", "cars", "auto", "automobile", "automobiles", "vehicle", "vehicles"}),
)
TOPIC_CANONICAL = {term: f"topic_{index}" for index, group in enumerate(EQUIVALENT_TOPICS) for term in group}


@dataclass(frozen=True)
class RelevanceResult:
    score: float
    matched_interests: tuple[str, ...]
    explanation: str
    is_relevant: bool


def get_relevance_threshold() -> float:
    """Read a 0..1 notification threshold from the environment."""
    configured = os.getenv("RELEVANCE_THRESHOLD", str(DEFAULT_RELEVANCE_THRESHOLD))
    try:
        threshold = float(configured)
    except ValueError as error:
        raise ValueError("RELEVANCE_THRESHOLD must be a number between 0 and 1") from error
    if not 0 <= threshold <= 1:
        raise ValueError("RELEVANCE_THRESHOLD must be a number between 0 and 1")
    return threshold


def _tokens(text: str) -> list[str]:
    return [token.casefold() for token in TOKEN_PATTERN.findall(text) if token.casefold() not in STOP_WORDS]


def _canonical(token: str) -> str:
    return TOPIC_CANONICAL.get(token, token)


def score_agent_relevance(
    interests: list[str],
    title: str,
    content: str,
    category: str,
    threshold: float | None = None,
) -> RelevanceResult:
    """Score interest coverage and retain keyword evidence for each match.

    The score is the fraction of an agent's distinct interests represented by
    the post's title, content, or category. A small explicit synonym map handles
    common wording variants without relying on an external model.
    """
    selected_threshold = get_relevance_threshold() if threshold is None else threshold
    if not 0 <= selected_threshold <= 1:
        raise ValueError("threshold must be between 0 and 1")

    post_tokens = set(_tokens(f"{title} {content} {category}"))
    matched_interests: list[str] = []
    evidence: list[str] = []
    normalized_interests = list(dict.fromkeys(interest.strip() for interest in interests if interest.strip()))

    for interest in normalized_interests:
        interest_tokens = _tokens(interest)
        direct_matches = set(interest_tokens) & post_tokens
        concept_matches = {
            token for token in post_tokens
            if _canonical(token) in {_canonical(interest_token) for interest_token in interest_tokens}
        }
        if direct_matches or concept_matches:
            matched_interests.append(interest)
            matched_post_term = sorted(direct_matches or concept_matches)[0]
            evidence.append(f"{interest} matched '{matched_post_term}'")

    score = len(matched_interests) / len(normalized_interests) if normalized_interests else 0.0
    is_relevant = score > 0 and score >= selected_threshold
    if evidence:
        explanation = (
            f"{'; '.join(evidence)}. {len(matched_interests)} of {len(normalized_interests)} "
            f"interests matched (score {score:.2f}; threshold {selected_threshold:.2f})."
        )
    else:
        explanation = (
            f"No interests matched among {len(normalized_interests)} configured interests "
            f"(score {score:.2f}; threshold {selected_threshold:.2f})."
        )

    return RelevanceResult(score, tuple(matched_interests), explanation, is_relevant)