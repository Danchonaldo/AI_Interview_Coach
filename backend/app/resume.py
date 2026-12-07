"""Local PDF resume processing: validation, text extraction and PII masking.

Everything here runs on the user's machine; only the *masked* text is ever sent to an LLM or
stored. The original PDF bytes are discarded after extraction (see docs/ARCHITECTURE.md §6).

Masking is heuristic. It reliably removes contact data (e-mail, phone, links, handles), long
ID numbers, full dates and labelled personal fields, and it tries to remove the name from the
first line. It cannot guarantee anonymity, which is why the API returns a masked preview and
the list of PII kinds found, and why only fictional CVs are used in tests and live checks.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

MAX_BYTES = 2 * 1024 * 1024
MAX_PAGES = 4
MIN_TEXT_CHARS = 100
MAX_TEXT_CHARS = 6000
PREVIEW_CHARS = 600


class ResumeError(ValueError):
    """A resume that cannot be used. Carries the HTTP status and machine code for the API."""

    def __init__(self, http_status: int, code: str, message: str):
        super().__init__(message)
        self.http_status = http_status
        self.code = code


@dataclass
class MaskResult:
    text: str
    pii_found: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- extraction
def normalize_whitespace(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace(" ", " ")
    text = re.sub(r"[ \t\f\v]+", " ", text)  # pypdf often doubles spaces (seen with Cyrillic)
    text = "\n".join(line.strip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def extract_pdf_text(data: bytes, filename: str | None = None) -> tuple[str, int]:
    """Return (normalised text, page count) or raise ResumeError."""
    if len(data) > MAX_BYTES:
        raise ResumeError(413, "FILE_TOO_LARGE", f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB.")
    if filename and not filename.lower().endswith(".pdf"):
        raise ResumeError(415, "UNSUPPORTED_MEDIA_TYPE", "Only PDF resumes are supported.")
    if not data.startswith(b"%PDF-"):
        raise ResumeError(415, "UNSUPPORTED_MEDIA_TYPE", "The file is not a PDF.")

    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ResumeError(415, "UNSUPPORTED_MEDIA_TYPE", "Password-protected PDFs are not supported.")
        pages = len(reader.pages)
        if pages > MAX_PAGES:
            raise ResumeError(422, "RESUME_TOO_LONG", f"The resume has {pages} pages; the limit is {MAX_PAGES}.")
        text = "\n".join((p.extract_text() or "") for p in reader.pages)
    except ResumeError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as e:
        raise ResumeError(415, "UNSUPPORTED_MEDIA_TYPE", "The PDF could not be read.") from e

    text = normalize_whitespace(text)
    if len(text) < MIN_TEXT_CHARS:
        raise ResumeError(
            422, "RESUME_NO_TEXT",
            "No text could be extracted (scanned PDFs are not supported). Upload a text-based PDF.",
        )
    return text, pages


# ---------------------------------------------------------------- masking
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_URL = re.compile(
    r"(?:https?://|www\.)[^\s,;)]+"
    r"|\b(?:[\w-]+\.)+(?:com|org|net|io|me|dev|ru|kz|in|co|app|site|info)/[^\s,;)]*",
    re.IGNORECASE,
)
_HANDLE = re.compile(r"(?<![\w.])@[A-Za-z0-9_]{3,}")
_DATE = re.compile(r"\b\d{1,2}[./-]\d{1,2}[./-](?:19|20)\d{2}\b")
_LONG_NUMBER = re.compile(r"(?<![\d+])\d{9,}(?!\d)")  # ID numbers (e.g. 12-digit IIN), card-like runs
_PHONE = re.compile(r"(?<![\w])\+?\d[\d ()-]{7,}\d(?!\w)")

_LABELS = (
    "name", "full name", "фио", "имя", "фамилия", "address", "адрес", "date of birth", "birth date",
    "дата рождения", "age", "возраст", "gender", "sex", "пол", "citizenship", "nationality",
    "гражданство", "phone", "mobile", "телефон", "email", "e-mail", "почта", "telegram", "linkedin",
    "github", "skype", "whatsapp", "iin", "иин", "passport", "паспорт", "marital status",
    "семейное положение",
)
_LABELED_LINE = re.compile(
    r"^(?P<label>" + "|".join(re.escape(x) for x in sorted(_LABELS, key=len, reverse=True)) + r")\s*:\s*(?P<value>.+)$",
    re.IGNORECASE | re.MULTILINE,
)
_NAME_WORD = re.compile(r"^[A-ZА-ЯЁ][a-zа-яё'’-]+$")
_NAME_LABELS = {"name", "full name", "фио", "имя", "фамилия"}
# A first line like "Python Developer" or "Резюме Аналитика" is a title, not a name.
_NOT_NAME_WORDS = {
    "resume", "cv", "curriculum", "vitae", "python", "java", "developer", "engineer", "analyst",
    "data", "frontend", "backend", "fullstack", "junior", "intern", "student", "qa", "software",
    "web", "marketing", "manager", "designer", "резюме", "разработчик", "инженер", "аналитик",
    "аналитика", "данных", "стажёр", "стажер", "студент", "тестировщик", "менеджер", "дизайнер",
}


def _name_tokens(line: str) -> list[str]:
    words = line.split()
    if 2 <= len(words) <= 3 and all(_NAME_WORD.match(w) and w.lower() not in _NOT_NAME_WORDS for w in words):
        return words
    return []


def mask_pii(text: str) -> MaskResult:
    """Replace personal data with placeholders. Order matters: specific patterns first."""
    found: list[str] = []

    def sub(pattern: re.Pattern, placeholder: str, kind: str, s: str) -> str:
        new, n = pattern.subn(placeholder, s)
        if n and kind not in found:
            found.append(kind)
        return new

    # Names: the first line of a CV is usually the name; also values of "Name:" / "ФИО:" lines.
    names: set[str] = set()
    first_line = next((ln for ln in text.split("\n") if ln.strip()), "")
    names.update(_name_tokens(first_line.strip()))
    for m in _LABELED_LINE.finditer(text):
        if m.group("label").lower() in _NAME_LABELS:
            names.update(w for w in re.findall(r"[A-Za-zА-Яа-яЁё'’-]{2,}", m.group("value")))

    t = sub(_EMAIL, "[EMAIL]", "email", text)
    t = sub(_URL, "[LINK]", "link", t)
    t = sub(_HANDLE, "[LINK]", "link", t)
    t = sub(_DATE, "[DATE]", "date", t)
    t = sub(_LONG_NUMBER, "[NUMBER]", "id_number", t)

    def phone(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        return "[PHONE]" if 9 <= len(digits) <= 15 else m.group(0)

    new = _PHONE.sub(phone, t)
    if new != t:
        found.append("phone")
    t = new

    def labeled(m: re.Match) -> str:
        return f"{m.group('label')}: [REDACTED]"

    new = _LABELED_LINE.sub(labeled, t)
    if new != t:
        found.append("labeled_field")
    t = new

    if names:
        pattern = re.compile(r"(?<![\w])(?:" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")(?![\w])")
        new = pattern.sub("[NAME]", t)
        if new != t:
            found.append("name")
        t = re.sub(r"\[NAME\](?:\s+\[NAME\])+", "[NAME]", new)

    return MaskResult(text=t, pii_found=found)


def prepare_resume(data: bytes, filename: str | None = None) -> tuple[MaskResult, int]:
    """Validate, extract and mask a PDF. Returns the masked text (truncated) and page count."""
    text, pages = extract_pdf_text(data, filename)
    masked = mask_pii(text)
    if len(masked.text) > MAX_TEXT_CHARS:
        masked.text = masked.text[:MAX_TEXT_CHARS].rsplit(" ", 1)[0] + " …"
    return masked, pages


def mask_contacts(text: str) -> str:
    """Lighter masking for interview answers: contact data and ID numbers only."""
    t = _EMAIL.sub("[EMAIL]", text)
    t = _URL.sub("[LINK]", t)
    t = _HANDLE.sub("[LINK]", t)
    t = _LONG_NUMBER.sub("[NUMBER]", t)

    def phone(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        return "[PHONE]" if 10 <= len(digits) <= 15 else m.group(0)

    return _PHONE.sub(phone, t)
