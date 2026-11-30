
import os
import base64
import argparse
import mimetypes
import subprocess
from contextlib import ExitStack
from pathlib import Path

from PIL import Image
from dotenv import load_dotenv
from openai import OpenAI

from app.schemas import OCRResult
from app.prompts import SYSTEM_PROMPT, build_user_prompt, build_composition_prompt


# Load environment variables from the OCR project folder
PROJECT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_DIR / ".env")


def transcribe_service_composition(image_paths, service_url):
    """Call the private OCR API using the current gcloud account."""
    import httpx

    if not service_url.startswith("https://"):
        raise ValueError("The private OCR service requires an HTTPS URL")
    if not image_paths:
        raise ValueError("At least one image is required")

    try:
        token = subprocess.run(
            ["gcloud", "auth", "print-identity-token"],
            check=True, stdout=subprocess.PIPE, text=True,
        ).stdout.strip()
    except subprocess.CalledProcessError as error:
        raise RuntimeError(
            "Google authentication failed before the OCR request. "
            "Restore Cloud Shell authorization and rerun the same evaluation to resume."
        ) from error
    if not token:
        raise RuntimeError("gcloud did not return an identity token")

    with ExitStack() as stack:
        files = []
        for image_path in image_paths:
            path = Path(image_path)
            mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            file = stack.enter_context(path.open("rb"))
            files.append(("files", (path.name, file, mime)))
        with httpx.Client(timeout=180) as client:
            response = client.post(
                f"{service_url.rstrip('/')}/transcribe-composition",
                headers={"Authorization": f"Bearer {token}"},
                files=files,
            )
            response.raise_for_status()
            payload = response.json()
    if payload.get("is_mock"):
        raise RuntimeError("The OCR service returned mock output during a live experiment")
    return OCRResult.model_validate(payload)


def image_to_data_url(image_path: str) -> str:
    """Validate and encode a local image for the API."""

    path = Path(image_path).expanduser()

    if not path.is_file():
        raise FileNotFoundError(f"Image not found: {path}")

    with Image.open(path) as img:
        image_format = img.format
        img.verify()

    mime_types = {
        "PNG": "image/png",
        "JPEG": "image/jpeg",
        "WEBP": "image/webp",
    }

    if image_format not in mime_types:
        raise ValueError("Only PNG, JPEG, and WEBP are supported")

    image_bytes = path.read_bytes()
    encoded_image = base64.b64encode(image_bytes).decode("utf-8")

    return f"data:{mime_types[image_format]};base64,{encoded_image}"


def transcribe_image(
    image_path: str,
    retrieved_context: str | None = None,
    model: str | None = None,
    system_prompt: str | None = None,
) -> OCRResult:
    """Transcribe handwriting with a hosted vision LLM."""

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not configured")

    image_url = image_to_data_url(image_path)

    client = OpenAI()

    response = client.responses.parse(
        model=model or os.getenv("OCR_MODEL", "gpt-4o-mini"),
        instructions=SYSTEM_PROMPT if system_prompt is None else system_prompt,
        input=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": build_user_prompt(retrieved_context),
                    },
                    {
                        "type": "input_image",
                        "image_url": image_url,
                        "detail": "high",
                    },
                ],
            }
        ],
        text_format=OCRResult,
        store=False,
    )

    if response.output_parsed is None:
        raise RuntimeError("No valid structured OCR result returned")

    return response.output_parsed


def transcribe_composition(
    image_paths: list[str | Path],
    retrieved_context: str | None = None,
    model: str | None = None,
    system_prompt: str | None = None,
) -> OCRResult:
    """
    Transcribe multiple pages of one student composition.
    All images are sent in page order in a single API request.
    """

    if not image_paths:
        raise ValueError("At least one image is required")

    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is not configured")

    # Build the user message
    content = [
        {
            "type": "input_text",
            "text": build_composition_prompt(retrieved_context),
        }
    ]

    # Attach all pages in order
    for image_path in image_paths:
        content.append(
            {
                "type": "input_image",
                "image_url": image_to_data_url(
                    str(image_path)
                ),
                "detail": "high",
            }
        )

    client = OpenAI()

    response = client.responses.parse(
        model=model or os.getenv(
            "OCR_MODEL", "gpt-4o-mini"
        ),
        instructions=SYSTEM_PROMPT if system_prompt is None else system_prompt,
        input=[
            {
                "role": "user",
                "content": content,
            }
        ],
        text_format=OCRResult,
        store=False,
    )

    if response.output_parsed is None:
        raise RuntimeError(
            "No valid structured OCR result returned"
        )

    return response.output_parsed


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True)
    args = parser.parse_args()

    result = transcribe_image(args.image)
    print(result.model_dump_json(indent=2))
