#!/usr/bin/env python3
"""Colloquial Roman Tinglish subtitle engine (single-line karaoke).

Step 1 (ASR, in asr.py): whisper-large-v3 (hosted, language="te") returns
    verbatim Telugu + per-word timestamps.
Step 2 (this module): syllabic transliteration via indic-transliteration
    (ITRANS) with deep-translator fallback.

Titles are rendered as ONE clean Roman line (no Telugu underlay) with
word-by-word karaoke: each spoken word sweats Bright-Yellow over White using
ASS {\\k<centis>} tags, Montserrat-Black 78, thick outline, bottom-center.
"""
import os
import re


# ---------------------------------------------------------------------------
# Telugu → English loanword lexicon (keep these in standard English spelling)
# ---------------------------------------------------------------------------
LOANWORDS = {
    "డాక్టర్": "Doctor",
    "జిమ్మీ": "Jimmy",
    "పార్టీ": "Party",
    "విస్కీ": "Whisky",
    "బీర్": "Beer",
    "హాస్పిటల్": "Hospital",
    "కాలేజ్": "College",
    "యూనివర్సిటీ": "University",
    "ఆఫీస్": "Office",
    "కంపెనీ": "Company",
    "సినిమా": "Cinema",
    "మూవీ": "Movie",
    "టైమ్": "Time",
    "ట్రైన్": "Train",
    "కార్": "Car",
    "బస్": "Bus",
    "బైక్": "Bike",
    "ఫోన్": "Phone",
    "మొబైల్": "Mobile",
    "ఇంటర్నెట్": "Internet",
    "కంప్యూటర్": "Computer",
    "ల్యాప్టాప్": "Laptop",
    "ఇంగ్లీష్": "English",
    "టాపిక్": "Topic",
    "ప్రాబ్లెమ్": "Problem",
    "క్వశ్చన్": "Question",
    "ఆన్సర్": "Answer",
    "సేల్": "Sale",
    "ఫ్రెండ్": "Friend",
    "గ్రూప్": "Group",
    "మెసేజ్": "Message",
    "వాట్సాప్": "WhatsApp",
    "ఇన్స్టాగ్రామ్": "Instagram",
    "ఫ్యామిలీ": "Family",
    "ప్రాజెక్ట్": "Project",
    "బిజినెస్": "Business",
    "మనీ": "Money",
    "జాబ్": "Job",
    "లక్కీ": "Lucky",
    "స్టోరీ": "Story",
    "ఛానల్": "Channel",
    "కిచెన్": "Kitchen",
    "ఏం": "EM",
}

# ---------------------------------------------------------------------------
# Colloquial Telugu → spoken-style Tinglish overrides.
# Applied word-by-word BEFORE aksharamukha so high-frequency/movie-dialogue
# words get the aspirated casual spellings watchers actually type
# (e.g. వాస్తవానికి → VAASTHAVAANIKI, చంపేస్తా → CHAMPESTHAA).
# ---------------------------------------------------------------------------
COLLOQUIAL_TE = {
    "వాస్తవానికి": "VAASTHAVAANIKI",
    "వాస్తవం": "VAASTHAVAM",
    "నిజమేనా": "NIJAMENAA",
    "చంపేస్తా": "CHAMPESTHAA",
    "చంపేస్తాడు": "CHAMPESTHADU",
    "చంపేస్తాను": "CHAMPESTHAANU",
    "మాట్లాడుతున్నారు": "MAATLADUTHUNNAARU",
    "మాట్లాడ్డునారు": "MAATLADUTHUNNAARU",
    "మాట్లాడుతున్నాడు": "MAATLADUTHUNNAADU",
    "మాట్లాడుతోంది": "MAATLADUTHOONDI",
    "మాట్లాడుతూ": "MAATLADUTHOO",
    "తాలింపులో": "THAALIMPULO",
    "వెల్లుల్లి": "VELLULLI",
    "మారిపోతుంది": "MAARIPOTHUNDI",
    "ఏట్టడు": "ETTADU",
    "ఇడిగురుంచే": "IDIGURUNCHE",
}

# ---------------------------------------------------------------------------
# IAST → Tinglish normalization (apply to the accented IAST romanization)
# ---------------------------------------------------------------------------
_IAST_REPLACEMENTS = [
    ("jñ", "jn"),      # జ్ఞ
    ("kṣ", "ksh"),     # క్ష
    ("cch", "ch"),     # ఛ్ఛ
    ("cc", "cch"),     # geminated చ → single ch, e.g. naccutuṃdi → nacchutundi
    ("ḍh", "dh"),
    ("ṭh", "th"),
    ("ḷh", "lh"),
    ("ṛh", "rh"),
    ("ś", "sh"),
    ("ṣ", "sh"),
    ("ṭ", "t"),
    ("ḍ", "d"),
    ("ṇ", "n"),
    ("ḷ", "l"),
    ("ṛ", "r"),
    ("ṅ", "n"),
    ("ñ", "n"),
    ("ā", "aa"),
    ("ī", "ee"),
    ("ū", "oo"),
    ("ē", "e"),
    ("ō", "o"),
    ("ĕ", "e"),
    ("ŏ", "o"),
    ("ĭ", "i"),
    ("ŭ", "u"),
    ("ḥ", "h"),
    # ITRANS-fallback overlays (never produced by IAST output)
    ("M", "ṃ"),
    ("H", "ḥ"),
    ("è", "e"),
    ("é", "e"),
    ("ê", "e"),
    ("ò", "o"),
    ("ô", "o"),
    ("î", "i"),
    ("û", "u"),
    ("I", "ee"),
    ("A", "aa"),
    ("U", "oo"),
    ("E", "ee"),
    ("O", "oo"),
]

_ANUSVARA_LOOKAHEAD = "pbmv"


def _anusvara_repl(match):
    """ṃ (anusvara) → 'm' before p/b/m/v/end, else 'n'."""
    after = match.string[match.end():] if match.end() < len(match.string) else ""
    if not after or after[0] in _ANUSVARA_LOOKAHEAD or after[0].isspace():
        return "m"
    return "n"


def _iast_to_tinglish(iast_text):
    """Normalize academic IAST diacritics into casual WhatsApp-style Tinglish."""
    if not iast_text:
        return ""
    s = iast_text
    for old, new in _IAST_REPLACEMENTS:
        s = s.replace(old, new)
    s = re.sub(r'(?<![ch])c(?![ch])', 'ch', s)  # lone చ → ch, never touches cc/cch
    s = re.sub("ṃ", _anusvara_repl, s)
    s = re.sub(r'[^A-Za-z0-9\s]', '', s).strip()
    s = re.sub(r'\s+', ' ', s)
    return s


# ---------------------------------------------------------------------------
# Primary transliteration: Telugu script → Tinglish
# ---------------------------------------------------------------------------
def _indic_tinglish(telugu_word):
    from indic_transliteration import sanscript
    return sanscript.transliterate(telugu_word, sanscript.TELUGU, sanscript.ITRANS)


def _deep_translator_tinglish(telugu_word):
    from deep_translator import GoogleTranslator
    out = GoogleTranslator(source="te", target="en").translate(telugu_word)
    return _iast_to_tinglish((out or "").lower())


def _word_to_tinglish(word):
    """Transliterate a single verbatim token to Tinglish, preserving loanwords."""
    if not word:
        return ""
    word = word.strip()
    # Common English loanwords keep standard English spelling.
    if word in LOANWORDS:
        return LOANWORDS[word]
    # Colloquial overrides (aspirated casual spelling) before generic IAST.
    if word in COLLOQUIAL_TE:
        return COLLOQUIAL_TE[word]
    # Already Latin script (e.g., Whisper returned English) → emit as-is.
    if word.isascii() and word.isalpha():
        return word
    # Telugu script → ITRANS phonetic transliteration.
    try:
        out = _indic_tinglish(word)
        out = _iast_to_tinglish(out.lower()) if any(c.isalpha() for c in out) else out
        if len(out) > 1:
            return out
    except Exception:
        pass
    # Fallback: light translation when transliteration model misses.
    try:
        out = _deep_translator_tinglish(word)
        if len(out) > 1:
            return out
    except Exception:
        pass
    return ""


def to_tinglish_advanced(telugu_text):
    """Full verbatim token list → clean UPPERCASE Tinglish (max 3 words)."""
    if not telugu_text or not telugu_text.strip():
        return ""
    tokens = [
        t for t in re.split(r'[\s,.;!?…]+', telugu_text.strip())
        if t and t.strip()
    ]
    # Reject pure punctuation noise
    cleaned = "".join(tokens)
    if len(cleaned) < 2:
        return ""
    words = [_word_to_tinglish(t) for t in tokens]
    words = [w for w in words if w]
    if not words:
        return ""
    return " ".join(words[:3]).upper()


# ---------------------------------------------------------------------------
# Cadence-aware chunking (2-4 words per line) using precise word timestamps
# ---------------------------------------------------------------------------
def chunk_words(words, min_words=2, max_words=3, pause_gap=0.45):
    """Group word objects into subtitle lines matching spoken cadence.

    Breaks a line when: max_words reached, or a >pause_gap silence precedes
    the next word and the current line holds >= min_words words.
    """
    chunks = []
    cur = []
    for w in words:
        break_chunk = False
        if cur:
            if len(cur) >= max_words:
                break_chunk = True
            elif (w.start - cur[-1].end) > pause_gap and len(cur) >= min_words:
                break_chunk = True
        if break_chunk:
            chunks.append(cur)
            cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    if len(chunks) >= 2 and len(chunks[-1]) < min_words:
        chunks[-2].extend(chunks[-1])
        chunks.pop()
    return chunks


# ---------------------------------------------------------------------------
# ASS / SRT builders
# ---------------------------------------------------------------------------
def format_ass_time(sec):
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = int(sec % 60)
    cs = int((sec - int(sec)) * 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def format_srt_time(sec):
    ms = int(round((sec - int(sec)) * 1000))
    return f"{int(sec // 3600):02d}:{int((sec % 3600) // 60):02d}:{int(sec % 60):02d},{ms:03d}"


def shift_segments(segments, t_offset):
    shifted = []
    for s in segments:
        st = max(0.0, s.start - t_offset)
        en = max(0.0, s.end - t_offset)
        if en > st:
            new_words = []
            for w in getattr(s, "words", []):
                w_st = max(0.0, w.start - t_offset)
                w_en = max(0.0, w.end - t_offset)
                new_words.append(type(w)(w.text, w_st, w_en))
            shifted.append(type(s)(s.text, st, en, new_words))
    return shifted


# Single-line karaoke style (Opus Clip): inactive words Crisp White, the
# active {\k}-swept word Neon Yellow, thick black outline + soft shadow,
# bottom-center above Reels/Shorts UI. Zero Telugu script — Roman only.
_ASS_HEADER = """\
[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Karaoke,Montserrat Black,72,&H00FFFFFF,&H0000E5FF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,6.0,1.0,2,40,40,480,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def _window_text(w_chunk):
    """One clean Roman Tinglish line for a word chunk."""
    verbatim = " ".join(w.text for w in w_chunk).strip()
    return to_tinglish_advanced(verbatim)


def _karaoke_body(w_chunk):
    """ASS body: per-word {\\k<centis>} sweeps (Yellow fill over White base)."""
    body = []
    for w in w_chunk:
        cs = max(1, int(round((w.end - w.start) * 100.0)))
        wt = _window_text([w])
        body.append(f"{{\\k{cs}}}{wt}")
    return " ".join(body)


def build_ass(segments, out_path, lang=None, include_verbatim=None):
    """Build an ASS file: one-line Roman karaoke captions.

    Words are grouped 1–3 per event (spoken cadence); each word gets a
    {\\k<dur>} tag so the ON-SCREEN word sweeps Bright-Yellow and upcoming
    words stay White. No Telugu underlay — one clean line only.
    """
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    events = []
    for s in segments:
        words = getattr(s, "words", [])
        if not words:
            continue
        for w_chunk in chunk_words(words, min_words=2, max_words=3):
            ling = _window_text(w_chunk)
            if len(ling) < 1:
                continue
            t_start = format_ass_time(w_chunk[0].start)
            t_end = format_ass_time(w_chunk[-1].end)
            body = _karaoke_body(w_chunk)
            events.append(f"Dialogue: 0,{t_start},{t_end},Karaoke,,0,0,0,,{body}")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(_ASS_HEADER + "\n".join(events) + "\n")
    return out_path


def build_srt(segments, out_path):
    """Build an SRT file mirroring the karaoke lines (Roman Tinglish only)."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    lines = []
    idx = 1
    for s in segments:
        words = getattr(s, "words", [])
        if not words:
            continue
        for w_chunk in chunk_words(words, min_words=2, max_words=3):
            ling = _window_text(w_chunk)
            if len(ling) < 1:
                continue
            lines.append(f"{idx}")
            lines.append(
                f"{format_srt_time(w_chunk[0].start)} --> "
                f"{format_srt_time(w_chunk[-1].end)}"
            )
            lines.append(ling)
            lines.append("")
            idx += 1
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return out_path