from __future__ import annotations
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageOps


SUPPORTED_FORMATS = {"PNG", "JPEG", "JPG"}

# validate and preprocess images into a format for model input
# image_bytes - raw bytes of image
# target_size - (width, height) to resize image if applicable
# returns - tuple of (processed image bytes, metadata dict)
def preprocess_image_bytes(
    image_bytes: bytes,
    *,
    target_size: tuple[int, int] | None = None,
) -> tuple[bytes, dict]:
    # validate image
    with Image.open(BytesIO(image_bytes)) as image:
        image_format = image.format

        if image_format not in SUPPORTED_FORMATS:
            raise ValueError(
                f"Unsupported image format: {image_format}"
            )

        # correct rotation information stored in the image metadata
        image = ImageOps.exif_transpose(image)

        # use the color mode expected by most vision models
        image = image.convert("RGB")

        # resize image if target size provided
        if target_size is not None:
            image = image.resize(target_size)

        # save processed image to bytes in PNG format
        output = BytesIO()
        image.save(output, format="PNG")

        # create metadata dict with info about processed image
        metadata = {
            "original_format": image_format,
            "processed_format": "PNG",
            "width": image.width,
            "height": image.height,
            "preprocessing_version": "image-preprocess-v1",
        }

        return output.getvalue(), metadata

# preprocess an image file and save as normalized PNG
# input_path - path to input image file
# output_path - path to save processed image file
# target_size - (width, height) to resize image if applicable
# returns - metadata dict about processed image
def preprocess_image_file(
    input_path: Path,
    output_path: Path,
    *,
    target_size: tuple[int, int] | None = None,
) -> dict:
    # validate input file exists
    processed_bytes, metadata = preprocess_image_bytes(
        input_path.read_bytes(),
        target_size=target_size,
    )

    # create output directory if doesn't exist and save processed image
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(processed_bytes)

    return metadata
