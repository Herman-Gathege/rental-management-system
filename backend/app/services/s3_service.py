# backend/app/services/s3_service.py
#
# LOCAL DISK VERSION — saves uploaded files to disk instead of S3.
# Same function signature as the original S3 version: upload_file(file_name, file_bytes).
#
# Files are saved under UPLOAD_DIR (default /app/uploads) and served by the
# backend's /uploads static mount (see app/main.py).
#
# Dec 2026: the returned link is built from PUBLIC_API_URL — the backend's
# PUBLIC address, the same one the frontend uses as VITE_API_URL (for
# example https://api.alphaone.africa). It must be set on the server: when it
# was missing, every upload was saved with a http://localhost:8000 link that
# only opens on a developer's machine. A warning is printed at startup if it
# isn't set. (Links saved that way are rewritten by the frontend's
# utils/fileUrl.js, so old uploads still open.)
#
# The original S3 version is kept below, commented out, for when storage
# moves to S3.

import os
from pathlib import Path

# Base directory where files are written inside the container. Matches the
# UPLOAD_DIR the static mount in main.py serves.
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "/app/uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Public base URL of the backend. Falls back to localhost for local dev only.
_DEV_FALLBACK = "http://localhost:8000"
PUBLIC_BASE_URL = (os.getenv("PUBLIC_API_URL") or _DEV_FALLBACK).rstrip("/")

if PUBLIC_BASE_URL == _DEV_FALLBACK:
    print(
        "[startup] PUBLIC_API_URL is not set — uploaded file links will point at "
        f"{_DEV_FALLBACK}. Set it to the backend's public URL on the server."
    )


def upload_file(file_name: str, file_bytes: bytes) -> str:
    """
    Save bytes to local disk under UPLOAD_DIR and return a public URL.

    file_name can contain forward slashes for nested folders
    (e.g. "tenant-documents/<id>/<uuid>-photo.jpg").
    """
    full_path = UPLOAD_DIR / file_name
    full_path.parent.mkdir(parents=True, exist_ok=True)

    with open(full_path, "wb") as f:
        f.write(file_bytes)

    return f"{PUBLIC_BASE_URL}/uploads/{file_name}"


# ─── Original S3 version (not in use) ─────────────────────────────────────
# import boto3
#
# s3 = boto3.client(
#     "s3",
#     aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
#     aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
#     region_name=os.getenv("AWS_REGION"),
# )
#
# def upload_file(file_name, file_bytes):
#     bucket = os.getenv("AWS_BUCKET_NAME")
#     s3.put_object(Bucket=bucket, Key=file_name, Body=file_bytes)
#     return f"https://{bucket}.s3.amazonaws.com/{file_name}"
