from __future__ import annotations
import hashlib
from pathlib import Path

# Calculate the SHA256 hash of a file at the given path
# path - path to the file to hash
# return - SHA256 hash of the file as a hexadecimal string
def sha256_file(path: Path) -> str:
    # create a new SHA256 has object
    digest = hashlib.sha256()

    # read the file in chunks
    with path.open("rb") as file:
        # update the hash object with the contents of the file
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()
