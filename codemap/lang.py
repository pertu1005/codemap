"""Language detection — detect Indonesian, English, or other (for output language)."""

import re


# Common Indonesian function words (high signal — rare in English)
ID_MARKERS = {
    "yang", "dan", "atau", "tidak", "tetapi", "untuk", "dari", "dengan",
    "akan", "sudah", "sedang", "telah", "bisa", "dapat", "harus", "perlu",
    "ini", "itu", "saya", "kamu", "kita", "kami", "mereka", "dia",
    "apa", "kenapa", "mengapa", "bagaimana", "kapan", "siapa", "dimana",
    "adalah", "ialah", "yaitu", "yakni", "merupakan",
    "lebih", "paling", "sangat", "sekali",
    "juga", "pula", "saja", "hanya", "cuma",
    "gua", "lu", "lo", "gw", "elu", "loe",
    "buat", "bikin", "kek", "kayak", "banget", "bgt",
    "kepada", "tentang",
}

EN_MARKERS = {
    "the", "and", "or", "but", "for", "from", "with", "what", "why",
    "how", "when", "where", "who", "which", "this", "that", "these",
    "those", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would",
    "could", "should", "may", "might", "must", "shall", "can",
    "in", "on", "at", "to", "of", "by", "as", "an", "a",
}


def detect_lang(text: str) -> str:
    """Return 'id' for Indonesian, 'en' for English."""
    if not text or len(text.strip()) < 5:
        return "en"

    words = [w for w in re.split(r"[^a-zA-Z']+", text.lower()) if w]
    if len(words) < 2:
        return "en"

    id_count = sum(1 for w in words if w in ID_MARKERS)
    en_count = sum(1 for w in words if w in EN_MARKERS)

    if id_count == 0 and en_count == 0:
        return "en"
    return "id" if id_count > en_count else "en"


def lang_instruction(lang: str) -> str:
    """Return a system-prompt suffix that pins output language."""
    if lang == "id":
        return (
            "\n\nIMPORTANT: Respond in INDONESIAN (Bahasa Indonesia). "
            "Use natural, professional Indonesian — not translation-flavored English. "
            "JSON keys/structure stay in English; only string values + prose go in Indonesian."
        )
    return "\n\nRespond in clear, professional English."
