import json
import re
import sys
import unicodedata
from pathlib import Path
from time import monotonic

import pymupdf

from app.core.config import ROOT, settings


class InvalidPDF(ValueError):
    pass


def normalized_text(raw: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", raw).replace("\x00", "")).strip()


def extract_pdf(file: Path) -> dict:
    chunks = []
    characters = ocr_pages = unread_pages = attempts = 0
    tessdata = ROOT / settings.ocr_tessdata_dir
    languages = "+".join(lang for lang in ("eng", "hin") if (tessdata / f"{lang}.traineddata").is_file())
    deadline = monotonic() + settings.pdf_timeout_seconds * 0.7
    ocr_failed = False
    try:
        with pymupdf.open(stream=file.read_bytes(), filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise InvalidPDF("This PDF is password-protected. Upload an unlocked copy.")
            if pdf.page_count > settings.max_pdf_pages:
                raise InvalidPDF(f"This PDF exceeds the {settings.max_pdf_pages}-page limit.")
            step = settings.pdf_chunk_chars - settings.pdf_chunk_overlap
            for page in pdf:
                text = normalized_text(page.get_text(sort=True))
                if (sum(character.isalnum() for character in text) < 12 and languages and not ocr_failed
                        and attempts < settings.max_ocr_pages and monotonic() < deadline and page.rect.get_area() > 0):
                    attempts += 1
                    dpi = min(175, int(72 * (4_000_000 / page.rect.get_area()) ** 0.5))
                    if dpi >= 36:
                        try:
                            textpage = page.get_textpage_ocr(language=languages, dpi=dpi, full=True, tessdata=str(tessdata))
                            recognized = normalized_text(page.get_text(textpage=textpage, sort=True))
                            if len(recognized) > len(text) and any(character.isalnum() for character in recognized):
                                text = recognized
                                ocr_pages += 1
                        except (RuntimeError, ValueError):
                            ocr_failed = True
                if not text:
                    unread_pages += 1
                characters += len(text)
                if characters > settings.max_pdf_text_chars:
                    raise InvalidPDF("This PDF contains too much text. Split it into chapters and try again.")
                for position, start in enumerate(range(0, len(text), step)):
                    end = start + settings.pdf_chunk_chars
                    chunks.append((page.number + 1, position, text[start:end]))
                    if end >= len(text):
                        break
            page_count = pdf.page_count
    except (pymupdf.FileDataError, pymupdf.EmptyFileError) as error:
        raise InvalidPDF("The PDF is damaged or could not be opened.") from error
    if not chunks:
        if not languages or ocr_failed or not settings.max_ocr_pages:
            raise InvalidPDF("No readable text was found and scan recognition is unavailable. Upload a PDF with a text layer.")
        raise InvalidPDF("No readable text was found. Try a clearer scan or a PDF with a text layer.")
    return {"page_count": page_count, "chunks": chunks, "ocr_pages": ocr_pages, "pages_without_text": unread_pages}


def main() -> None:
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    try:
        result = extract_pdf(Path(sys.argv[1]))
    except InvalidPDF as error:
        print(json.dumps({"invalid": str(error)}))
    else:
        print(json.dumps(result))


if __name__ == "__main__":
    main()
