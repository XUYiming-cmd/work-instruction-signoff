from contextlib import closing
from io import BytesIO
from threading import Lock
import pypdfium2 as pdfium

from support import Fault, need

# PDFium document and bitmap access must be serialized.
pdf_lock = Lock()


def pdf_page(raw, number):
    try:
        with pdf_lock, closing(pdfium.PdfDocument(raw)) as doc:
            count = len(doc)
            need(1 <= number <= count, "previewPage")
            with closing(doc[number - 1]) as page:
                width, height = page.get_size()
                need(width > 0 and height > 0, "pdf")
                scale = min(1632 / width, 2240 / height)
                with closing(page.render(scale=scale)) as bitmap, closing(bitmap.to_pil()) as image:
                    output = BytesIO()
                    image.save(output, format="PNG")
            return output.getvalue(), "image/png", {"X-Page-Count": str(count)}
    except Fault:
        raise
    except Exception as exc:
        raise Fault("pdf") from exc
