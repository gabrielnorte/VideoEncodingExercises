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


def _filename_from_disposition(disposition: str | None, fallback: str) -> str:
    if disposition:
        match = re.search(r'filename="?([^";]+)"?', disposition)
        if match:
            return match.group(1)
    return fallback


def _safe_filename(filename: str) -> str:
    filename = re.sub(r"[^A-Za-z0-9._-]+", "_", filename).strip("._")
    return filename[:180] or "processed-output"


def add_output(
    *,
    workflow: str,
    content: bytes,
    media_type: str,
    filename: str,
) -> dict | None:
    if not content or not media_type.startswith(("video/", "image/")):
        return None

    entry_id = uuid.uuid4().hex
    filename = _safe_filename(filename)
    stored_path = HISTORY_DIR / f"{entry_id}_{filename}"
    stored_path.write_bytes(content)
    entry = {
        "id": entry_id,
        "workflow": workflow,
        "filename": filename,
        "media_type": media_type,
        "size_bytes": len(content),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "download_url": f"/processing-history/{entry_id}/download",
    }

    with _lock:
        _entries.insert(0, entry)
        removed = _entries[MAX_HISTORY_ENTRIES:]
        del _entries[MAX_HISTORY_ENTRIES:]
    for old in removed:
        old_path = HISTORY_DIR / f"{old['id']}_{old['filename']}"
        old_path.unlink(missing_ok=True)
    return entry


def remember_response(request, response) -> dict | None:
    return add_output(
        workflow=request.url.path,
        content=response["body"],
        media_type=response["media_type"],
        filename=response["filename"],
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
