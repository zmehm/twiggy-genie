"""Phrase matching shared by catalogue discovery and chat selection guards."""
import re
import unicodedata


def words(value):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold())


def phrase_matches(query, name):
    needle, haystack = words(query), words(name)
    return bool(needle) and any(haystack[i:i+len(needle)] == needle
                                for i in range(len(haystack)-len(needle)+1))


def requested_dish(message, dish_names, restaurant_names):
    """Retain catalogue food phrases in direct requests, including unavailable plain variants.

    This is a conservative guard, not the ordering parser. The model still resolves
    quantities, constraints and edits. Restaurant references are excluded first.
    """
    direct = bool(re.search(r"\b(order|get|give|show|find|want|like|have|craving)\b", message, re.I))
    text = " ".join(words(message))
    for name in sorted(restaurant_names, key=len, reverse=True):
        text = re.sub(r"\b" + re.escape(" ".join(words(name))) + r"\b", " ", text)
    phrases = set()
    for name in dish_names:
        base = " ".join(words(name.split("(", 1)[0]))
        if base:
            phrases.add(base)
            head = base.split()[-1]
            phrases.add(head)
            phrases.add("plain " + head)
    matches = [p for p in phrases if phrase_matches(p, text)]
    # Multiple distinct foods need the model's normal clarification, not a forced choice.
    longest = [p for p in matches if not any(p != q and phrase_matches(p, q) for q in matches)]
    if len(longest) != 1:
        return None
    candidate = longest[0]
    # Bare food names are discovery requests too; don't reinterpret negatives or edits.
    remainder = words(text)
    for word in words(candidate):
        remainder.remove(word)
    return candidate if direct or set(remainder) <= {"please", "options", "any"} else None
