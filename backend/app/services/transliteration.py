"""Transliteration Service for Indic Scripts to English Latin.

PRD Section 8.2 (V2-WP3):
- Patient self-registration: Name in any script, transliterated on the server.
- Supports Devanagari (Hindi, Marathi) and Kannada Unicode mappings.
- Clean fallback for Latin strings.
"""

import re
import unicodedata

# Devanagari mappings
DEVANAGARI_MAP = {
    # Vowels
    "\u0905": "a", "\u0906": "aa", "\u0907": "i", "\u0908": "ee", "\u0909": "u",
    "\u090A": "oo", "\u090B": "ri", "\u090E": "e", "\u090F": "e", "\u0910": "ai",
    "\u0912": "o", "\u0913": "o", "\u0914": "au",
    # Consonants
    "\u0915": "ka", "\u0916": "kha", "\u0917": "ga", "\u0918": "gha", "\u0919": "nga",
    "\u091A": "cha", "\u091B": "chha", "\u091C": "ja", "\u091D": "jha", "\u091E": "nya",
    "\u091F": "ta", "\u0920": "tha", "\u0921": "da", "\u0922": "dha", "\u0923": "na",
    "\u0924": "ta", "\u0925": "tha", "\u0926": "da", "\u0927": "dha", "\u0928": "na",
    "\u092A": "pa", "\u092B": "pha", "\u092C": "ba", "\u092D": "bha", "\u092E": "ma",
    "\u092F": "ya", "\u0930": "ra", "\u0932": "la", "\u0933": "la", "\u0935": "va",
    "\u0936": "sha", "\u0937": "sha", "\u0938": "sa", "\u0939": "ha",
    # Matras (Vowel signs)
    "\u093E": "aa", "\u093F": "i", "\u0940": "ee", "\u0941": "u", "\u0942": "oo",
    "\u0943": "ri", "\u0947": "e", "\u0948": "ai", "\u094B": "o", "\u094C": "au",
    # Virama (Halant)
    "\u094D": "",
    # Anusvara & Visarga
    "\u0902": "n", "\u0903": "h",
}

# Kannada mappings
KANNADA_MAP = {
    # Vowels
    "\u0C85": "a", "\u0C86": "aa", "\u0C87": "i", "\u0C88": "ee", "\u0C89": "u",
    "\u0C8A": "oo", "\u0C8B": "ri", "\u0C8E": "e", "\u0C8F": "ee", "\u0C90": "ai",
    "\u0C92": "o", "\u0C93": "oo", "\u0C94": "au",
    # Consonants
    "\u0C95": "ka", "\u0C96": "kha", "\u0C97": "ga", "\u0C98": "gha", "\u0C99": "nga",
    "\u0C9A": "cha", "\u0C9B": "chha", "\u0C9C": "ja", "\u0C9D": "jha", "\u0C9E": "nya",
    "\u0C9F": "ta", "\u0CA0": "tha", "\u0CA1": "da", "\u0CA2": "dha", "\u0CA3": "na",
    "\u0CA4": "ta", "\u0CA5": "tha", "\u0CA6": "da", "\u0CA7": "dha", "\u0CA8": "na",
    "\u0CAA": "pa", "\u0CAB": "pha", "\u0CAC": "ba", "\u0CAD": "bha", "\u0CAE": "ma",
    "\u0CAF": "ya", "\u0CB0": "ra", "\u0CB1": "ra", "\u0CB2": "la", "\u0CB3": "la",
    "\u0CB5": "va", "\u0CB6": "sha", "\u0CB7": "sha", "\u0CB8": "sa", "\u0CB9": "ha",
    # Matras
    "\u0CBE": "aa", "\u0CBF": "i", "\u0CC0": "ee", "\u0CC1": "u", "\u0CC2": "oo",
    "\u0CC3": "ri", "\u0CC6": "e", "\u0CC7": "ee", "\u0CC8": "ai", "\u0CCA": "o",
    "\u0CCB": "oo", "\u0CCC": "au",
    # Halant (Virama)
    "\u0CCD": "",
    # Anusvara
    "\u0C82": "m",
}


def transliterate_to_english(text: str) -> str:
    """Convert Indic (Kannada, Devanagari) text into Latin phonetic spelling."""
    if not text or not isinstance(text, str):
        return ""

    text = text.strip()
    # If string is already ASCII/Latin letters, format and return
    if all(ord(c) < 128 for c in text):
        return " ".join(word.capitalize() for word in text.split())

    words = text.split()
    transliterated_words = []

    for word in words:
        result = []
        i = 0
        n = len(word)
        while i < n:
            char = word[i]
            next_char = word[i + 1] if i + 1 < n else None

            # Check Devanagari
            if char in DEVANAGARI_MAP:
                mapping = DEVANAGARI_MAP[char]
                # If current is consonant ending in 'a' and next is a vowel sign or virama, drop inherent 'a'
                if mapping.endswith("a") and next_char in DEVANAGARI_MAP:
                    next_mapped = DEVANAGARI_MAP[next_char]
                    if next_char in ["\u093E", "\u093F", "\u0940", "\u0941", "\u0942", "\u0943", "\u0947", "\u0948", "\u094B", "\u094C"]:
                        mapping = mapping[:-1] + next_mapped
                        i += 1
                    elif next_char == "\u094D":  # Virama
                        mapping = mapping[:-1]
                        i += 1
                result.append(mapping)
            # Check Kannada
            elif char in KANNADA_MAP:
                mapping = KANNADA_MAP[char]
                if mapping.endswith("a") and next_char in KANNADA_MAP:
                    next_mapped = KANNADA_MAP[next_char]
                    if next_char in ["\u0CBE", "\u0CBF", "\u0CC0", "\u0CC1", "\u0CC2", "\u0CC3", "\u0CC6", "\u0CC7", "\u0CC8", "\u0CCA", "\u0CCB", "\u0CCC"]:
                        mapping = mapping[:-1] + next_mapped
                        i += 1
                    elif next_char == "\u0CCD":  # Virama
                        mapping = mapping[:-1]
                        i += 1
                result.append(mapping)
            else:
                # ASCII or other characters
                result.append(char)
            i += 1

        t_word = "".join(result).strip()
        if t_word:
            transliterated_words.append(t_word.capitalize())

    final_name = " ".join(transliterated_words)
    # Remove redundant doubled consonants/vowels artifacts
    final_name = re.sub(r"([a-z])\1{2,}", r"\1\1", final_name, flags=re.IGNORECASE)
    return final_name if final_name else text
