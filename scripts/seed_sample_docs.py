#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DOCS_DIR = ROOT / "sample_docs"


def main() -> int:
    parser = argparse.ArgumentParser(description="Upload sample documents to the RAG Gateway.")
    parser.add_argument("--api-base", default="http://localhost:8000", help="FastAPI base URL.")
    parser.add_argument(
        "--docs-dir",
        default=str(DEFAULT_DOCS_DIR),
        help="Directory of sample docs.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Upload even if filename already exists.",
    )
    args = parser.parse_args()

    api_base = args.api_base.rstrip("/") + "/"
    docs_dir = Path(args.docs_dir).resolve()
    if not docs_dir.exists():
        print(f"Docs directory not found: {docs_dir}", file=sys.stderr)
        return 1

    existing_filenames = set()
    if not args.force:
        existing_filenames = fetch_existing_filenames(api_base)

    docs = sorted(
        path
        for path in docs_dir.iterdir()
        if path.suffix.lower() in {".md", ".markdown", ".txt", ".pdf"}
    )
    if not docs:
        print(f"No supported sample documents found in {docs_dir}", file=sys.stderr)
        return 1

    uploaded = 0
    skipped = 0
    for path in docs:
        if path.name in existing_filenames:
            print(f"SKIP {path.name}: already uploaded")
            skipped += 1
            continue

        metadata = {
            "source": "sample_demo",
            "category": path.stem,
            "demo": True,
        }
        try:
            response = upload_document(api_base=api_base, path=path, metadata=metadata)
        except RuntimeError as exc:
            print(f"FAIL {path.name}: {exc}", file=sys.stderr)
            return 1

        print(
            f"OK   {response['filename']} -> {response['id']} "
            f"({response['chunk_count']} chunks, {response['status']})"
        )
        uploaded += 1

    print(f"\nUploaded {uploaded}; skipped {skipped}.")
    return 0


def fetch_existing_filenames(api_base: str) -> set[str]:
    try:
        payload = request_json(api_base, "documents?limit=200&offset=0")
    except RuntimeError:
        return set()
    return {
        item["filename"]
        for item in payload.get("items", [])
        if item.get("status") in {"indexed", "processing"}
    }


def upload_document(
    api_base: str,
    path: Path,
    metadata: dict[str, str | bool],
) -> dict[str, object]:
    boundary = f"----rag-gateway-{uuid.uuid4().hex}"
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    body = build_multipart_body(
        boundary=boundary,
        fields={"metadata": json.dumps(metadata)},
        files={
            "file": {
                "filename": path.name,
                "content_type": content_type,
                "content": path.read_bytes(),
            }
        },
    )
    headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
    return request_json(api_base, "documents/upload", data=body, headers=headers)


def build_multipart_body(
    boundary: str,
    fields: dict[str, str],
    files: dict[str, dict[str, object]],
) -> bytes:
    lines: list[bytes] = []

    for name, value in fields.items():
        lines.extend(
            [
                f"--{boundary}".encode(),
                f'Content-Disposition: form-data; name="{name}"'.encode(),
                b"",
                value.encode(),
            ]
        )

    for name, file_info in files.items():
        filename = str(file_info["filename"])
        content_type = str(file_info["content_type"])
        content = file_info["content"]
        if not isinstance(content, bytes):
            raise TypeError("file content must be bytes")

        lines.extend(
            [
                f"--{boundary}".encode(),
                (
                    f'Content-Disposition: form-data; name="{name}"; '
                    f'filename="{filename}"'
                ).encode(),
                f"Content-Type: {content_type}".encode(),
                b"",
                content,
            ]
        )

    lines.append(f"--{boundary}--".encode())
    lines.append(b"")
    return b"\r\n".join(lines)


def request_json(
    api_base: str,
    path: str,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, object]:
    request = Request(
        urljoin(api_base, path),
        data=data,
        headers=headers or {},
        method="POST" if data is not None else "GET",
    )
    try:
        with urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
    except URLError as exc:
        raise RuntimeError(f"Could not reach API: {exc.reason}") from exc


if __name__ == "__main__":
    raise SystemExit(main())
