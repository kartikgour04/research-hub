import logging

logger = logging.getLogger(__name__)


def extract_pdf_text(file, max_pages=3, max_chars=4000):
    """Return plain text from the first pages of a PDF, or '' if it cannot be read.

    Scanned PDFs (images only) have no text layer, so they return ''.
    """
    try:
        import pdfplumber
    except ImportError:  # pragma: no cover - dependency missing
        return ''
    try:
        file.seek(0)
        chunks = []
        with pdfplumber.open(file) as pdf:
            for page in pdf.pages[:max_pages]:
                chunks.append(page.extract_text() or '')
        file.seek(0)
        text = ' '.join(' '.join(chunks).split())
        return text[:max_chars]
    except Exception as exc:  # pdfminer raises many different errors
        logger.info('Could not extract PDF text: %s', exc)
        try:
            file.seek(0)
        except Exception:
            pass
        return ''
