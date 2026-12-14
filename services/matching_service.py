import os
import re
from dataclasses import dataclass


TOKEN_PATTERN = re.compile(r"[a-z0-9]+", re.IGNORECASE)
DEFAULT_RELEVANCE_THRESHOLD = 0.25
DESCRIPTION_KEYWORD_WEIGHT = 0.2
MAX_DESCRIPTION_KEYWORDS = 8
STOP_WORDS = {
    "a", "about", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "in", "into", "is", "it", "of", "on", "or", "our", "the", "their", "this",
    "to", "we", "with", "you", "your",
}
FIELD_WEIGHTS = {"title": 1.0, "category": 0.95, "content": 0.85}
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
    matched_subscriptions: tuple[str, ...]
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


def _phrases(text: str) -> set[tuple[str, ...]]:
    tokens = _tokens(text)
    return {
        tuple(tokens[start:end])
        for start in range(len(tokens))
        for end in range(start + 1, len(tokens) + 1)
    }


def _phrase_strength(phrase: str, post_fields: dict[str, set[tuple[str, ...]]]) -> tuple[float, str]:
    """Return the strongest field-weighted exact or partial keyword evidence."""
    phrase_tokens = _tokens(phrase)
    if not phrase_tokens:
        return 0.0, ""

    canonical_phrase = tuple(_canonical(token) for token in phrase_tokens)
    best_strength = 0.0
    best_evidence = ""
    for field_name, field_weight in FIELD_WEIGHTS.items():
        field_phrases = post_fields[field_name]
        for post_phrase in sorted(field_phrases, key=lambda item: (len(item), item)):
            canonical_post = tuple(_canonical(token) for token in post_phrase)
            if canonical_phrase == canonical_post or (
                len(canonical_phrase) == 1 and canonical_phrase[0] == canonical_post[0]
            ):
                alias_used = tuple(phrase_tokens) != post_phrase
                strength = field_weight * (0.8 if alias_used else 1.0)
                evidence = f"'{ ' '.join(post_phrase)}' in the post {field_name}"
                if alias_used:
                    evidence += " (related keyword)"
                if strength > best_strength:
                    best_strength, best_evidence = strength, evidence

            if len(phrase_tokens) > 1:
                post_tokens = set(post_phrase)
                matched_tokens = {
                    token for token in phrase_tokens
                    if any(_canonical(token) == _canonical(post_token) for post_token in post_tokens)
                }
                coverage = len(matched_tokens) / len(set(phrase_tokens))
                if coverage >= 0.67:
                    strength = coverage * field_weight * 0.7
                    evidence = (
                        f"{len(matched_tokens)} of {len(set(phrase_tokens))} keywords from "
                        f"'{phrase}' in the post {field_name}"
                    )
                    if strength > best_strength:
                        best_strength, best_evidence = strength, evidence

    return best_strength, best_evidence


def score_agent_relevance(
    interests: list[str],
    title: str,
    content: str,
    category: str,
    threshold: float | None = None,
    description: str = "",
    subscriptions: list[str] | None = None,
) -> RelevanceResult:
    """Score post/profile keywords, with interests primary and subscriptions secondary.

    Exact phrase matches score strongest, especially in the title. Category and
    content matches receive lower field weights. Partial multi-word keyword
    overlap is discounted and requires at least two-thirds coverage. Description
    keywords add at most 0.20 to the score. When interests are configured, total
    subscription weight is capped at half the total interest weight.
    """
    selected_threshold = get_relevance_threshold() if threshold is None else threshold
    if not 0 <= selected_threshold <= 1:
        raise ValueError("threshold must be between 0 and 1")

    post_fields = {
        "title": _phrases(title),
        "category": _phrases(category),
        "content": set().union(*(_phrases(sentence) for sentence in re.split(r"[.!?;\n]+", content))),
    }
    matched_interests: list[str] = []
    matched_subscriptions: list[str] = []
    interest_evidence: list[str] = []
    subscription_evidence: list[str] = []
    weighted_score = 0.0
    normalized_interests = list(dict.fromkeys(interest.strip() for interest in interests if interest.strip()))
    normalized_subscriptions = list(
        dict.fromkeys(topic.strip() for topic in (subscriptions or []) if topic.strip())
    )
    for interest in normalized_interests:
        strength, evidence = _phrase_strength(interest, post_fields)
        if strength > 0:
            weighted_score += strength
            matched_interests.append(interest)
            interest_evidence.append(f"Interest '{interest}' matched {evidence} (weight {strength:.2f})")

    if normalized_interests:
        subscription_total_weight = min(0.5 * len(normalized_interests), float(len(normalized_subscriptions)))
    else:
        subscription_total_weight = float(len(normalized_subscriptions))
    subscription_weight = (
        subscription_total_weight / len(normalized_subscriptions)
        if normalized_subscriptions
        else 0.0
    )
    for subscription in normalized_subscriptions:
        strength, evidence = _phrase_strength(subscription, post_fields)
        if strength > 0:
            weighted_score += strength * subscription_weight
            matched_subscriptions.append(subscription)
            subscription_evidence.append(
                f"Subscription '{subscription}' matched {evidence} (weight {subscription_weight * strength:.2f})"
            )

    interest_tokens = {token for interest in normalized_interests for token in _tokens(interest)}
    description_keywords = [
        token for token in dict.fromkeys(_tokens(description)) if token not in interest_tokens
    ][:MAX_DESCRIPTION_KEYWORDS]
    description_evidence: list[str] = []
    description_strengths: list[float] = []
    for keyword in description_keywords:
        strength, evidence = _phrase_strength(keyword, post_fields)
        if strength > 0:
            description_strengths.append(strength)
            description_evidence.append(
                f"Description keyword '{keyword}' matched {evidence} (lower weight {DESCRIPTION_KEYWORD_WEIGHT:.2f})"
            )

    description_score = (
        DESCRIPTION_KEYWORD_WEIGHT * sum(description_strengths) / len(description_keywords)
        if description_keywords
        else 0.0
    )
    profile_weight = (
        len(normalized_interests)
        + subscription_total_weight
        + (DESCRIPTION_KEYWORD_WEIGHT if description_keywords else 0.0)
    )
    score = (weighted_score + description_score) / max(1.0, profile_weight)
    score = min(1.0, score)
    is_relevant = score > 0 and score >= selected_threshold
    evidence = interest_evidence + subscription_evidence + description_evidence
    if evidence:
        matched_count = len(matched_interests)
        interest_summary = f"{matched_count} of {len(normalized_interests)} interests matched"
        if normalized_subscriptions:
            interest_summary += (
                f"; {len(matched_subscriptions)} of {len(normalized_subscriptions)} "
                "subscriptions matched"
            )
        if description_evidence:
            interest_summary += f"; {len(description_evidence)} lower-weight description keywords matched"
        explanation = (
            f"{'; '.join(evidence)}. {interest_summary}; "
            f"weighted score {score:.2f}, threshold {selected_threshold:.2f}."
        )
    else:
        explanation = (
            f"No interest or description keywords matched "
            f"(score {score:.2f}; threshold {selected_threshold:.2f})."
        )

    return RelevanceResult(
        score,
        tuple(matched_interests),
        tuple(matched_subscriptions),
        explanation,
        is_relevant,
    )