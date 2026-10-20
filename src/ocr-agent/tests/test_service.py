import io
from fastapi.testclient import TestClient
from PIL import Image
from app.service import app

client = TestClient(app)

def make_image():
    output = io.BytesIO()
    Image.new("RGB", (50, 50), "white").save(output, format="PNG")
    return output.getvalue()

def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["mode"] == "mock"

def test_single_page():
    r = client.post("/transcribe", files={"file": ("page.png", make_image(), "image/png")})
    assert r.status_code == 200
    assert r.json()["verbatim"] == "[MOCK OUTPUT]"
    assert r.json()["is_mock"] is True

def test_multiple_pages():
    payload = [("files", (f"page{i}.png", make_image(), "image/png")) for i in [1,2]]
    r = client.post("/transcribe-composition", files=payload)
    assert r.status_code == 200
    assert r.json()["needs_review"] is True
    assert r.json()["is_mock"] is True

def test_invalid_image_rejected():
    r = client.post("/transcribe", files={"file": ("page.png", b"invalid", "image/png")})
    assert r.status_code == 415
