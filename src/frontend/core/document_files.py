"""On-demand scan previews/exports, scoped to one browser session."""
import base64
from io import BytesIO
from pathlib import Path
import re
import tempfile

from PIL import Image
import streamlit.components.v2 as components

ASSETS = Path(__file__).with_name('document_files_assets')
_files = components.component(
    'scan_file_links', html='<div class="file-links"></div>',
    css=(ASSETS/'files.css').read_text(), js=(ASSETS/'files.js').read_text(),
)
MAX_PDF_BYTES = 32 * 1024 * 1024


def scan_bundle(client, record_id, num_pages):
    """Read only when requested. Build the PDF a page at a time, not all RGBs at once."""
    thumbnails = []
    with tempfile.TemporaryDirectory(prefix='edutranscribe-scan-') as folder:
        pdf_path = Path(folder)/'scan.pdf'
        for page in range(1, num_pages + 1):
            content = client.get_page_image(record_id, page)
            with Image.open(BytesIO(content)) as source:
                image = source.convert('RGB')
                try:
                    image.save(pdf_path, format='PDF', append=page > 1, resolution=150, quality=95)
                    if pdf_path.stat().st_size > MAX_PDF_BYTES:
                        raise ValueError('This scan is too large to export together. Open or download individual page images instead.')
                    image.thumbnail((360, 460))
                    thumb = BytesIO()
                    image.save(thumb, format='PNG')
                    thumbnails.append(thumb.getvalue())
                finally:
                    image.close()
        if not num_pages:
            raise ValueError('This scan has no pages.')
        pdf = pdf_path.read_bytes()
    return {'pdf': pdf, 'thumbnails': thumbnails}


def document_file_links(pdf, filename, key):
    """The browser opens/downloads a Blob; no public storage URL is generated."""
    safe_name = re.sub(r'[^a-zA-Z0-9_.-]', '_', filename)
    return _files(key=key, data={
        'base64': base64.b64encode(pdf).decode('ascii'),
        'mime': 'application/pdf', 'filename': safe_name,
    })
