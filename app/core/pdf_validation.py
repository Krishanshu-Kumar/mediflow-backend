"""
Structural checks for uploaded PDFs. This rejects broken files and common
active content; it is not a virus scanner.
"""
from io import BytesIO

from pypdf import PdfReader
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

# Dictionary keys that carry scripts, automatic actions, attachments or forms code
_FORBIDDEN_KEYS = {"/JavaScript", "/JS", "/AA", "/EmbeddedFiles", "/EF", "/XFA"}
# Action types (/S) that run code, start programs, send data or open other files
_FORBIDDEN_ACTIONS = {
    "/JavaScript", "/Launch", "/SubmitForm", "/ImportData",
    "/GoToR", "/GoToE", "/Rendition",
}
_FORBIDDEN_TYPES = {"/EmbeddedFile"}
_FORBIDDEN_SUBTYPES = {"/RichMedia", "/FileAttachment"}
_MAX_OBJECTS = 100_000


class MalformedPdfError(ValueError):
    """The file cannot be parsed as a well-formed, unencrypted PDF."""


class UnsafePdfError(ValueError):
    """The PDF contains active or embedded content."""


def _is_forbidden(node: DictionaryObject) -> bool:
    if _FORBIDDEN_KEYS.intersection(node.keys()):
        return True
    for key, forbidden in (
        ("/S", _FORBIDDEN_ACTIONS),
        ("/Type", _FORBIDDEN_TYPES),
        ("/Subtype", _FORBIDDEN_SUBTYPES),
    ):
        value = node.get(key)  # get() resolves an indirect reference
        if isinstance(value, str) and value in forbidden:
            return True
    return False


def _scan(reader: PdfReader) -> None:
    """Walk every object reachable from the trailer (iterative, loop-safe)."""
    stack = [reader.trailer]
    seen: set[tuple[int, int]] = set()
    visited = 0
    while stack:
        node = stack.pop()
        if isinstance(node, IndirectObject):
            ref = (node.idnum, node.generation)
            if ref in seen:
                continue
            seen.add(ref)
            node = node.get_object()
        visited += 1
        if visited > _MAX_OBJECTS:
            raise MalformedPdfError("too many objects")
        if isinstance(node, DictionaryObject):
            if _is_forbidden(node):
                raise UnsafePdfError("active or embedded content")
            # raw values, so references are tracked in `seen`
            stack.extend(dict.values(node))
        elif isinstance(node, ArrayObject):
            stack.extend(list.__iter__(node))


def check_pdf(content: bytes) -> None:
    """Raise MalformedPdfError or UnsafePdfError if the PDF must be rejected."""
    try:
        reader = PdfReader(BytesIO(content), strict=True)
        if reader.is_encrypted:
            raise MalformedPdfError("encrypted")
        if len(reader.pages) == 0:
            raise MalformedPdfError("no pages")
        _scan(reader)
    except (MalformedPdfError, UnsafePdfError):
        raise
    except Exception as exc:  # the parser can fail in many ways on bad input
        raise MalformedPdfError(str(exc)) from exc
