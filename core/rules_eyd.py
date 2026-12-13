from __future__ import annotations

import re
from typing import Collection, Mapping, Sequence

from core.models import (
    CATEGORY_EYD,
    CONFIDENCE_HIGH,
    CONFIDENCE_REVIEW,
    SEVERITY_INFO,
    SEVERITY_WARNING,
    Issue,
    ParagraphSpan,
    iter_paragraph_spans,
    make_issue,
    preserve_case,
)
from core.rules_lexical import LEXICAL_WORD_PATTERN, normalize_lookup_key

SEPARATED_DI_PATTERN = re.compile(
    r"(?<!\w)(di)[ \t]+([A-Za-zÀ-ÖØ-öø-ÿ]{3,})(?!\w)",
    re.IGNORECASE,
)


def _overlaps_any(start: int, end: int, spans: Sequence[tuple[int, int]]) -> bool:
    return any(start < sp_end and end > sp_start for sp_start, sp_end in spans)


def _pair_to_regex(phrase: str) -> str:
    escaped = re.escape(phrase)
    return escaped.replace(r"\ ", r"(?:[ \t]+|-)")


def _phrase_to_regex(phrase: str) -> str:
    escaped = re.escape(phrase)
    escaped = escaped.replace(r"\ ", r"\s+")
    escaped = escaped.replace(r"\'", "'").replace("'", r"['’]")
    return escaped


def detect_bound_form_issues(
    text: str,
    bound_forms: Mapping[str, object],
    whitelist: Collection[str] | None = None,
    paragraph_spans: Sequence[ParagraphSpan] | None = None,
) -> list[Issue]:
    spans = (
        list(paragraph_spans)
        if paragraph_spans is not None
        else iter_paragraph_spans(text)
    )
    whitelist_set = frozenset(
        normalize_lookup_key(word) for word in (whitelist or ()) if word.strip()
    )

    explicit_raw = bound_forms.get("explicit_pairs", {})
    explicit_pairs: dict[str, str] = (
        {normalize_lookup_key(str(k)): str(v).strip() for k, v in explicit_raw.items()}
        if isinstance(explicit_raw, Mapping)
        else {}
    )
    safe_prefixes = tuple(
        sorted(
            (str(p).strip().lower() for p in bound_forms.get("safe_prefixes", ()) if str(p).strip()),
            key=len,
            reverse=True,
        )
    )
    blocked_followers = frozenset(
        str(w).strip().lower()
        for w in bound_forms.get("blocked_followers", ())
        if str(w).strip()
    )

    explicit_pattern: re.Pattern[str] | None = None
    if explicit_pairs:
        sorted_pairs = sorted(explicit_pairs.keys(), key=len, reverse=True)
        joined_pairs = "|".join(_pair_to_regex(pair) for pair in sorted_pairs)
        explicit_pattern = re.compile(rf"(?<!\w)(?:{joined_pairs})(?!\w)", re.IGNORECASE)

    prefix_pattern: re.Pattern[str] | None = None
    if safe_prefixes:
        joined_prefixes = "|".join(re.escape(p) for p in safe_prefixes)
        prefix_pattern = re.compile(
            rf"(?<!\w)({joined_prefixes})([ \t]+|-)([A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ0-9]*)(?!\w)",
            re.IGNORECASE,
        )

    issues: list[Issue] = []

    for span in spans:
        line = span.text
        occupied: list[tuple[int, int]] = []

        if explicit_pattern is not None:
            for match in explicit_pattern.finditer(line):
                raw_match = match.group(0)
                norm_space = normalize_lookup_key(raw_match.replace("-", " "))
                if (
                    norm_space in whitelist_set
                    or normalize_lookup_key(raw_match) in whitelist_set
                    or norm_space not in explicit_pairs
                ):
                    continue
                suggestion = preserve_case(raw_match, explicit_pairs[norm_space])
                if suggestion == raw_match:
                    continue

                occupied.append(match.span())
                issues.append(
                    make_issue(
                        text=text,
                        rule_id="eyd_bound_form",
                        category=CATEGORY_EYD,
                        severity=SEVERITY_WARNING,
                        confidence=CONFIDENCE_HIGH,
                        start=span.start + match.start(),
                        end=span.start + match.end(),
                        paragraph_index=span.index,
                        suggestion=suggestion,
                        replacement_safe=True,
                        message=(
                            f"Bentuk terikat ditulis serangkai dengan kata berikutnya "
                            f"menurut EYD V: ubah '{raw_match}' menjadi '{suggestion}'."
                        ),
                    )
                )

        if prefix_pattern is not None:
            for match in prefix_pattern.finditer(line):
                if _overlaps_any(match.start(), match.end(), occupied):
                    continue
                raw_match = match.group(0)
                prefix, sep, follower = match.group(1), match.group(2), match.group(3)
                norm_raw = normalize_lookup_key(raw_match)
                norm_space = normalize_lookup_key(f"{prefix} {follower}")
                follower_lower = follower.lower()

                if (
                    norm_raw in whitelist_set
                    or norm_space in whitelist_set
                    or follower_lower in blocked_followers
                ):
                    continue

                if follower.islower():
                    suggestion = preserve_case(raw_match, f"{prefix.lower()}{follower_lower}")
                    confidence = CONFIDENCE_HIGH
                    safe = True
                    message = (
                        f"Bentuk terikat '{prefix.lower()}-' yang diikuti kata dasar "
                        f"ditulis serangkai menjadi '{suggestion}'."
                    )
                elif raw_match.isupper():
                    suggestion = f"{prefix}{follower}".upper()
                    confidence = CONFIDENCE_REVIEW
                    safe = False
                    message = (
                        f"Periksa apakah bentuk terikat '{raw_match}' sebaiknya "
                        f"ditulis serangkai menjadi '{suggestion}'."
                    )
                elif sep == "-":
                    # Menurut EYD V, tanda hubung dipakai sebelum huruf kapital/singkatan (misal non-Indonesia, non-ASN)
                    continue
                elif prefix.islower():
                    suggestion = f"{prefix}-{follower}"
                    confidence = CONFIDENCE_REVIEW
                    safe = False
                    message = (
                        f"Bentuk terikat sebelum kata berhuruf kapital atau singkatan "
                        f"diberi tanda hubung menurut EYD V: '{suggestion}'."
                    )
                else:
                    suggestion = f"{prefix}{follower_lower}"
                    confidence = CONFIDENCE_REVIEW
                    safe = False
                    message = (
                        f"Tinjau penulisan bentuk terikat '{raw_match}': gunakan "
                        f"'{suggestion}' (atau '{prefix}-{follower}' jika diikuti nama diri)."
                    )

                if suggestion == raw_match:
                    continue

                occupied.append(match.span())
                issues.append(
                    make_issue(
                        text=text,
                        rule_id="eyd_bound_form",
                        category=CATEGORY_EYD,
                        severity=SEVERITY_WARNING,
                        confidence=confidence,
                        start=span.start + match.start(),
                        end=span.start + match.end(),
                        paragraph_index=span.index,
                        suggestion=suggestion,
                        replacement_safe=safe,
                        message=message,
                    )
                )

    return issues


def detect_di_ke_issues(
    text: str,
    di_ke_rules: Mapping[str, object],
    whitelist: Collection[str] | None = None,
    paragraph_spans: Sequence[ParagraphSpan] | None = None,
) -> list[Issue]:
    spans = (
        list(paragraph_spans)
        if paragraph_spans is not None
        else iter_paragraph_spans(text)
    )
    whitelist_set = frozenset(
        normalize_lookup_key(word) for word in (whitelist or ()) if word.strip()
    )

    attached_raw = di_ke_rules.get("attached_prepositions", {})
    attached_map: dict[str, str] = (
        {normalize_lookup_key(str(k)): str(v).strip() for k, v in attached_raw.items()}
        if isinstance(attached_raw, Mapping)
        else {}
    )
    passive_verbs = frozenset(
        str(v).strip().lower()
        for v in di_ke_rules.get("separated_passive_verbs", ())
        if str(v).strip()
    )
    kan_exceptions = frozenset(
        str(v).strip().lower()
        for v in di_ke_rules.get("kan_noun_exceptions", ())
        if str(v).strip()
    )

    issues: list[Issue] = []

    for span in spans:
        line = span.text

        if attached_map:
            for match in LEXICAL_WORD_PATTERN.finditer(line):
                raw_word = match.group(0)
                norm_word = normalize_lookup_key(raw_word)
                if norm_word in whitelist_set or norm_word not in attached_map:
                    continue
                suggestion = preserve_case(raw_word, attached_map[norm_word])
                if suggestion == raw_word:
                    continue
                issues.append(
                    make_issue(
                        text=text,
                        rule_id="eyd_di_ke_split",
                        category=CATEGORY_EYD,
                        severity=SEVERITY_WARNING,
                        confidence=CONFIDENCE_REVIEW,
                        start=span.start + match.start(),
                        end=span.start + match.end(),
                        paragraph_index=span.index,
                        suggestion=suggestion,
                        replacement_safe=False,
                        message=(
                            f"Kata depan 'di'/'ke' penunjuk tempat atau arah ditulis terpisah. "
                            f"Tinjau perubahan '{raw_word}' menjadi '{suggestion}'."
                        ),
                    )
                )

        for match in SEPARATED_DI_PATTERN.finditer(line):
            raw_match = match.group(0)
            verb = match.group(2)
            # Hindari salah deteksi nama tempat/wilayah yang diawali huruf kapital (misal "di Pekan", "di Medan")
            if verb[0].isupper() and not raw_match.isupper():
                continue

            verb_lower = verb.lower()
            norm_phrase = f"di {verb_lower}"
            if norm_phrase in whitelist_set or verb_lower in whitelist_set:
                continue

            is_known_verb = verb_lower in passive_verbs
            # Heuristik -kan mengecualikan nomina berawalan pe-/ke- (misal pendidikan, kebijakan, percetakan)
            is_kan_verb = (
                verb_lower.endswith("kan")
                and len(verb_lower) >= 6
                and verb_lower not in kan_exceptions
                and not verb_lower.startswith(("pe", "ke"))
            )
            if not (is_known_verb or is_kan_verb):
                continue

            suggestion = preserve_case(raw_match, f"di{verb_lower}")
            if suggestion == raw_match:
                continue

            issues.append(
                make_issue(
                    text=text,
                    rule_id="eyd_di_passive_merge",
                    category=CATEGORY_EYD,
                    severity=SEVERITY_WARNING,
                    confidence=CONFIDENCE_REVIEW,
                    start=span.start + match.start(),
                    end=span.start + match.end(),
                    paragraph_index=span.index,
                    suggestion=suggestion,
                    replacement_safe=False,
                    message=(
                        f"Awalan pasif 'di-' ditulis serangkai dengan kata kerja. "
                        f"Tinjau perubahan '{raw_match}' menjadi '{suggestion}'."
                    ),
                )
            )

    return issues


def detect_redundant_phrase_issues(
    text: str,
    redundant_phrases: Mapping[str, Mapping[str, str | None]],
    whitelist: Collection[str] | None = None,
    paragraph_spans: Sequence[ParagraphSpan] | None = None,
) -> list[Issue]:
    if not redundant_phrases:
        return []

    spans = (
        list(paragraph_spans)
        if paragraph_spans is not None
        else iter_paragraph_spans(text)
    )
    whitelist_set = frozenset(
        normalize_lookup_key(word) for word in (whitelist or ()) if word.strip()
    )

    normalized_phrases: dict[str, tuple[str | None, str]] = {}
    for raw_key, entry in redundant_phrases.items():
        key = normalize_lookup_key(raw_key)
        if not key or key in whitelist_set:
            continue
        raw_sugg = entry.get("suggestion")
        suggestion = raw_sugg.strip() if isinstance(raw_sugg, str) and raw_sugg.strip() else None
        reason = str(entry.get("reason", "")).strip() or "Frasa mubazir; pertimbangkan bentuk lebih ringkas."
        normalized_phrases[key] = (suggestion, reason)

    if not normalized_phrases:
        return []

    sorted_keys = sorted(normalized_phrases.keys(), key=len, reverse=True)
    joined = "|".join(_phrase_to_regex(phrase) for phrase in sorted_keys)
    pattern = re.compile(rf"(?<!\w)(?:{joined})(?!\w)", re.IGNORECASE)

    issues: list[Issue] = []

    for span in spans:
        for match in pattern.finditer(span.text):
            raw_match = match.group(0)
            norm_key = normalize_lookup_key(raw_match)
            if norm_key in whitelist_set or norm_key not in normalized_phrases:
                continue

            base_suggestion, reason = normalized_phrases[norm_key]
            suggestion = (
                preserve_case(raw_match, base_suggestion)
                if base_suggestion is not None
                else None
            )
            issues.append(
                make_issue(
                    text=text,
                    rule_id="eyd_redundant_phrase",
                    category=CATEGORY_EYD,
                    severity=SEVERITY_INFO,
                    confidence=CONFIDENCE_REVIEW,
                    start=span.start + match.start(),
                    end=span.start + match.end(),
                    paragraph_index=span.index,
                    suggestion=suggestion,
                    replacement_safe=False,
                    message=reason,
                )
            )

    return issues


def detect_eyd_issues(
    text: str,
    bound_forms: Mapping[str, object],
    di_ke_rules: Mapping[str, object],
    redundant_phrases: Mapping[str, Mapping[str, str | None]],
    whitelist: Collection[str] | None = None,
    paragraph_spans: Sequence[ParagraphSpan] | None = None,
) -> list[Issue]:
    spans = (
        list(paragraph_spans)
        if paragraph_spans is not None
        else iter_paragraph_spans(text)
    )
    issues: list[Issue] = []
    issues.extend(
        detect_bound_form_issues(
            text=text,
            bound_forms=bound_forms,
            whitelist=whitelist,
            paragraph_spans=spans,
        )
    )
    issues.extend(
        detect_di_ke_issues(
            text=text,
            di_ke_rules=di_ke_rules,
            whitelist=whitelist,
            paragraph_spans=spans,
        )
    )
    issues.extend(
        detect_redundant_phrase_issues(
            text=text,
            redundant_phrases=redundant_phrases,
            whitelist=whitelist,
            paragraph_spans=spans,
        )
    )
    return issues