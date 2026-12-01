"""Shared paths and helpers for module 4 (review insights).

Run the steps in order from the repo root:

    python modules/4_reviews/s01_language_sentences.py
    python modules/4_reviews/s02_translate.py --since 2024-01-01      # pass 1
    python modules/4_reviews/s03_topics.py
    python modules/4_reviews/s04_drivers_shrinkage.py
    python modules/4_reviews/s05_export.py
    python modules/4_reviews/s02_translate.py --before 2024-01-01     # pass 2 (background)
"""
from __future__ import annotations

import re
import unicodedata

from airbnb import config

SINCE = "2024-01-01"          # the site and the models use reviews from this date on
SEED = config.RANDOM_SEED

PROCESSED = config.PROCESSED_DIR
INTERIM = config.INTERIM_DIR / "reviews"
MODELS = config.DATA_DIR / "models"            # git-ignored downloads (fastText, CT2 model)
OUT = config.REPO_ROOT / "reports" / "review_insights"   # small result tables (committed)

REVIEW_LANG = PROCESSED / "review_lang.parquet"             # one row per review
SENTENCES_RAW = INTERIM / "sentences_raw.parquet"           # one row per sentence, before translation
MT_CACHE = INTERIM / "mt_cache"                             # translated chunks, one parquet each
SENTENCES = PROCESSED / "review_sentences.parquet"          # final sentence table (text_en)

for _p in (INTERIM, MODELS, OUT, MT_CACHE):
    _p.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Sentence splitting
# ---------------------------------------------------------------------------
# Reviews are short and informal, so a transparent rule is enough: cut after
# . ! ? … (and the CJK forms 。！？) when followed by a space or, for CJK, by
# anything. A few common abbreviations are protected.
_ABBR = re.compile(r"\b(?:e\.g|i\.e|etc|vs|approx|apt|st|ave|blvd|dr|mr|mrs|ms|no|min|hr|hrs|ca|u\.s|a\.m|p\.m)\.$",
                   re.IGNORECASE)
_CUT = re.compile(r"(?<=[.!?…])[\"')\]]*\s+|(?<=[。！？])")
_HAS_LETTER = re.compile(r"[^\W\d_]", re.UNICODE)


def split_sentences(text: str, max_chars: int = 400) -> list[str]:
    """'Great place. Loved it!' -> ['Great place.', 'Loved it!']"""
    if not isinstance(text, str) or not text:
        return []
    parts, buf = [], ""
    for piece in _CUT.split(text):
        if not piece:
            continue
        buf = f"{buf} {piece}".strip() if buf else piece.strip()
        if _ABBR.search(buf) or re.search(r"\b\d+\.$", buf):   # "approx." / "1." -> keep going
            continue
        parts.append(buf)
        buf = ""
    if buf:
        parts.append(buf)
    out = []
    for p in parts:
        if not _HAS_LETTER.search(p):          # "!!!", "5/5", emoji only
            continue
        while len(p) > max_chars:              # run-on text with no punctuation
            cut = p.rfind(" ", 0, max_chars)
            cut = cut if cut > max_chars // 2 else max_chars
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        if p:
            out.append(p)
    return out


def non_latin_share(text: str) -> float:
    """Share of letters that are not Latin script (CJK, Cyrillic, Hangul, Arabic ...)."""
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    non = sum(1 for ch in letters if "LATIN" not in unicodedata.name(ch, ""))
    return non / len(letters)


# ---------------------------------------------------------------------------
# Languages: fastText (ISO 639-1) -> NLLB-200 (FLORES) codes, and display names
# ---------------------------------------------------------------------------
LANGS = {
    "es": ("spa_Latn", "Spanish"), "fr": ("fra_Latn", "French"), "de": ("deu_Latn", "German"),
    "it": ("ita_Latn", "Italian"), "pt": ("por_Latn", "Portuguese"), "nl": ("nld_Latn", "Dutch"),
    "zh": ("zho_Hans", "Chinese"), "ko": ("kor_Hang", "Korean"), "ja": ("jpn_Jpan", "Japanese"),
    "ru": ("rus_Cyrl", "Russian"), "sv": ("swe_Latn", "Swedish"), "da": ("dan_Latn", "Danish"),
    "no": ("nob_Latn", "Norwegian"), "fi": ("fin_Latn", "Finnish"), "pl": ("pol_Latn", "Polish"),
    "cs": ("ces_Latn", "Czech"), "sk": ("slk_Latn", "Slovak"), "hu": ("hun_Latn", "Hungarian"),
    "ro": ("ron_Latn", "Romanian"), "bg": ("bul_Cyrl", "Bulgarian"), "uk": ("ukr_Cyrl", "Ukrainian"),
    "el": ("ell_Grek", "Greek"), "tr": ("tur_Latn", "Turkish"), "he": ("heb_Hebr", "Hebrew"),
    "ar": ("arb_Arab", "Arabic"), "fa": ("pes_Arab", "Persian"), "hi": ("hin_Deva", "Hindi"),
    "th": ("tha_Thai", "Thai"), "vi": ("vie_Latn", "Vietnamese"), "id": ("ind_Latn", "Indonesian"),
    "ms": ("zsm_Latn", "Malay"), "tl": ("tgl_Latn", "Tagalog"), "ca": ("cat_Latn", "Catalan"),
    "gl": ("glg_Latn", "Galician"), "eu": ("eus_Latn", "Basque"), "hr": ("hrv_Latn", "Croatian"),
    "sr": ("srp_Cyrl", "Serbian"), "sl": ("slv_Latn", "Slovenian"), "lt": ("lit_Latn", "Lithuanian"),
    "lv": ("lvs_Latn", "Latvian"), "et": ("est_Latn", "Estonian"), "is": ("isl_Latn", "Icelandic"),
    "af": ("afr_Latn", "Afrikaans"), "hy": ("hye_Armn", "Armenian"), "ka": ("kat_Geor", "Georgian"),
    "bn": ("ben_Beng", "Bengali"), "ta": ("tam_Taml", "Tamil"), "ur": ("urd_Arab", "Urdu"),
    "mn": ("khk_Cyrl", "Mongolian"), "kk": ("kaz_Cyrl", "Kazakh"), "sq": ("als_Latn", "Albanian"),
    "mk": ("mkd_Cyrl", "Macedonian"), "sw": ("swh_Latn", "Swahili"),
}
LANG_NAME = {"en": "English", **{k: v[1] for k, v in LANGS.items()}}
NLLB_CODE = {k: v[0] for k, v in LANGS.items()}
