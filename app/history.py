import mimetypes
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse


MAX_HISTORY_ENTRIES = 15
HISTORY_DIR = Path(os.getenv("VIDEO_OUTPUT_ROOT") or Path(__file__).resolve().parent.parent / "outputs") / "history"
HISTORY_DIR.mkdir(parents=True, exist_ok=True)

router = APIRouter(tags=["processing-history"])
_entries = []
_lock = threading.Lock()


def clean_history_storage() -> None:
    for path in HISTORY_DIR.iterdir():
        if path.is_file():
            path.unlink()


def _output_filename(workflow: str, media_type: str, created_at: datetime) -> str:
    name = "-".join(part for part in workflow.strip("/").split("/") if part)
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", name).strip("-") or "processed-output"
    extension = mimetypes.guess_extension(media_type) or ".bin"
    if extension == ".jpe":
        extension = ".jpg"
    timestamp = created_at.strftime("%Y%m%dT%H%M%S%fZ")
    return f"{name}_{timestamp}{extension}"


def _register_output(
    *,
    workflow: str,
    media_type: str,
    filename: str,
    stored_path: Path,
    size_bytes: int,
    created_at: datetime,
) -> dict:
    entry_id = stored_path.stem.split("_", 1)[0]
    entry = {
        "id": entry_id,
        "workflow": workflow,
        "filename": filename,
        "media_type": media_type,
        "size_bytes": size_bytes,
        "created_at": created_at.isoformat(),
        "download_url": f"/processing-history/{entry_id}/download",
    }

    with _lock:
        _entries.insert(0, entry)
        removed = _entries[MAX_HISTORY_ENTRIES:]
        del _entries[MAX_HISTORY_ENTRIES:]
    for old in removed:
        (HISTORY_DIR / f"{old['id']}_{old['filename']}").unlink(missing_ok=True)
    return entry


async def capture_output(workflow: str, media_type: str, body_iterator):
    created_at = datetime.now(timezone.utc)
    filename = _output_filename(workflow, media_type, created_at)
    entry_id = uuid.uuid4().hex
    stored_path = HISTORY_DIR / f"{entry_id}_{filename}"
    size_bytes = 0

    try:
        with stored_path.open("wb") as output:
            async for chunk in body_iterator:
                output.write(chunk)
                size_bytes += len(chunk)
                yield chunk
        if size_bytes:
            _register_output(
                workflow=workflow,
                media_type=media_type,
                filename=filename,
                stored_path=stored_path,
                size_bytes=size_bytes,
                created_at=created_at,
            )
        else:
            stored_path.unlink(missing_ok=True)
    except BaseException:
        stored_path.unlink(missing_ok=True)
        raise


def add_output(*, workflow: str, content: bytes, media_type: str) -> dict | None:
    if not content or not media_type.startswith(("video/", "image/")):
        return None

    created_at = datetime.now(timezone.utc)
    filename = _output_filename(workflow, media_type, created_at)
    entry_id = uuid.uuid4().hex
    stored_path = HISTORY_DIR / f"{entry_id}_{filename}"
    stored_path.write_bytes(content)
    return _register_output(
        workflow=workflow,
        media_type=media_type,
        filename=filename,
        stored_path=stored_path,
        size_bytes=len(content),
        created_at=created_at,
    )


@router.get("/processing-history")
def list_history():
    with _lock:
        return {"entries": [entry.copy() for entry in _entries], "limit": MAX_HISTORY_ENTRIES}


@router.get("/processing-history/{entry_id}/download")
def download_history_entry(entry_id: str):
    with _lock:
        entry = next((item for item in _entries if item["id"] == entry_id), None)
    if entry is None:
        raise HTTPException(status_code=404, detail="History entry not found")
    path = HISTORY_DIR / f"{entry['id']}_{entry['filename']}"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="History output is no longer available")
    return FileResponse(
        path,
        media_type=entry["media_type"],
        filename=entry["filename"],
    )


@router.delete("/processing-history/{entry_id}")
def delete_history_entry(entry_id: str):
    with _lock:
        entry = next((item for item in _entries if item["id"] == entry_id), None)
        if entry is not None:
            _entries.remove(entry)
    if entry is None:
        raise HTTPException(status_code=404, detail="History entry not found")
    (HISTORY_DIR / f"{entry['id']}_{entry['filename']}").unlink(missing_ok=True)
    return {"deleted": entry_id}


@router.delete("/processing-history")
def clear_history():
    with _lock:
        entries = list(_entries)
        _entries.clear()
    for entry in entries:
        (HISTORY_DIR / f"{entry['id']}_{entry['filename']}").unlink(missing_ok=True)
    return {"deleted": len(entries)}
