"""Conservative comparisons of explicit claims with the same subject and scope.

Only aligned claims produce warnings. Unmatched statements are left unclassified.
"""
import re
from collections import defaultdict
from decimal import Decimal
from itertools import combinations

# Keep qualifiers on both sides of a predicate in its key, including dates,
# environment names and units. A different subject must not trigger a warning.
_STATES = {
    word: (yes, polarity)
    for yes, no in (
        ("enabled", "disabled"), ("on", "off"), ("true", "false"), ("yes", "no"),
        ("required", "optional"), ("allowed", "prohibited"), ("possible", "impossible"),
        ("correct", "incorrect"), ("right", "wrong"), ("always", "never"),
    )
    for word, polarity in ((yes, True), (no, False))
}
_MODAL = re.compile(r"\b(can(?:not)?|must|should|will|is|are|was|were|has|have|does|do)\b(?: (not)\b)?")
_STATE = re.compile(r"\b(?:(?:is|are|was|were) )?(not )?(" + "|".join(_STATES) + r")\b")
_VALUE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(milliseconds?|seconds?|minutes?|hours?|days?|weeks?|months?|years?|ms|%)"
                    r"(?!\w)")
_SPLIT = re.compile(r"(?<=[?])|[;!\n]+|\.(?=\s|$)")
_UNCERTAIN = re.compile(r"\b(if|unless|might|may|could|perhaps|either|or|between|approximately|about)\b")
_COPULA = re.compile(r"\b(is|are|was|were|equals)\s*$")


def _claims(text):
    for sentence in _SPLIT.split((text or "").casefold().replace("’", "'")):
        clause = " ".join(sentence.replace("can't", "cannot").split()).strip(" .")
        if not clause or "?" in clause or _UNCERTAIN.search(clause) or clause.count(" not ") > 1:
            continue
        states = list(_STATE.finditer(clause))
        # A state can be part of an action ("can turn alerts on").
        # Compare the whole action as well as any explicit state pair.
        modal = _MODAL.search(clause)
        if modal and (not states or modal[1] in {"can", "cannot", "must", "should", "will"}):
            subject = clause[:modal.start()].strip()
            predicate = clause[modal.end():].strip()
            if subject and predicate:
                verb = "can" if modal[1] == "cannot" else modal[1]
                yield ("modal", subject, verb, predicate), not (modal[2] or modal[1] == "cannot"), modal[0]
        if len(states) == 1:
            match = states[0]
            subject = clause[:match.start()].strip(" :=,")
            suffix = clause[match.end():].strip()
            # Avoid treating prepositions such as 'on Friday' as a state.
            if not subject or (match[2] in ("on", "off") and suffix):
                continue
            family, positive = _STATES[match[2]]
            tense = "past" if match[0].startswith(("was ", "were ")) else "present"
            # Allow "required" vs "not required" without inferring that
            # "not optional" and "not required" are opposites.
            if family in ("required", "allowed", "always"):
                yield ("literal", subject, match[2], suffix, tense), not match[1], match[0]
                if match[1]:
                    continue
            yield ("state", subject, family, suffix, tense), positive != bool(match[1]), match[0]
        values = list(_VALUE.finditer(clause))
        if len(values) == 1:
            match = values[0]
            prefix = clause[:match.start()].rstrip()
            if not (_COPULA.search(prefix) or prefix.endswith((":", "="))):
                continue
            unit = match[2] if match[2] == "ms" else match[2].removesuffix("s")
            yield ("quantity", prefix, unit, clause[match.end():].strip()), Decimal(match[1]), match[0]


def find_conflicts(chunks):
    """Return stable source pairs in both the generator and validator formats."""
    groups = defaultdict(dict)
    for chunk in chunks:
        if not getattr(chunk, "document_id", None) or not getattr(chunk, "chunk_id", None):
            continue
        key = (str(chunk.document_id), str(chunk.chunk_id))
        for claim, value, wording in _claims(chunk.text or ""):
            groups[claim].setdefault(key, {})[value] = (chunk, wording)

    conflicts = {}
    for claim, entries in sorted(groups.items()):
        # If a passage contains both alternatives, abstain on that passage.
        singles = [(key, *next(iter(values.items()))) for key, values in sorted(entries.items())
                   if len(values) == 1]
        for (a, left, (first, x)), (b, right, (second, y)) in combinations(singles, 2):
            if a[0] == b[0] or left == right or (a, b) in conflicts:
                continue
            titles = [getattr(c, "document_title", "") or str(c.document_id) for c in (first, second)]
            conflicts[a, b] = {
                "chunk_ids": [a[1], b[1]], "document_ids": [a[0], b[0]],
                "chunk1_id": a[1], "chunk2_id": b[1],
                "documents": " vs ".join(titles), "contradiction": (x, y),
                "type": "contradiction", "severity": "high",
                "description": f"Potential conflict about {claim[1]!r}: {x!r} vs {y!r}",
                "chunk1_snippet": first.text[:200], "chunk2_snippet": second.text[:200],
                "text1_snippet": first.text[:100], "text2_snippet": second.text[:100],
            }
    return [conflicts[pair] for pair in sorted(conflicts)]
