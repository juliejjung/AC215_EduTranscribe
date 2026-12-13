from io import BytesIO

from PIL import Image
import pytest

from core.document_files import scan_bundle


class Source:
    def __init__(self):
        self.calls=[]
    def get_page_image(self, record_id, page):
        self.calls.append((record_id,page))
        with Image.new('RGB',(800+page,1000),'white') as image:
            out=BytesIO();image.save(out,format='PNG');return out.getvalue()


def test_bundle_reads_each_page_and_exports_a_multipage_pdf():
    source=Source()
    bundle=scan_bundle(source,'sample',2)
    assert source.calls==[('sample',1),('sample',2)]
    assert bundle['pdf'].startswith(b'%PDF-')
    # The final page tree includes both pages after incremental append.
    assert b'/Count 2' in bundle['pdf']
    assert len(bundle['thumbnails'])==2
    for thumb in bundle['thumbnails']:
        with Image.open(BytesIO(thumb)) as image:
            assert image.width<=360 and image.height<=460


def test_failed_or_oversized_export_is_not_returned(monkeypatch):
    monkeypatch.setattr('core.document_files.MAX_PDF_BYTES',1)
    with pytest.raises(ValueError,match='too large'):
        scan_bundle(Source(),'sample',1)
    with pytest.raises(ValueError,match='no pages'):
        scan_bundle(Source(),'sample',0)
