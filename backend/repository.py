import json
import uuid
import sys
import os
from datetime import datetime, timezone
from typing import List, Optional
from models import NoteCreate, NoteUpdate

IS_WINDOWS = sys.platform == "win32"

NOTES_FILE = os.path.join(os.path.dirname(__file__), "notes.json")


def _lock_shared(f):
    if not IS_WINDOWS:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_SH)

def _lock_exclusive(f):
    if not IS_WINDOWS:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_EX)

def _unlock(f):
    if not IS_WINDOWS:
        import fcntl
        fcntl.flock(f, fcntl.LOCK_UN)


class NoteRepository:
    def __init__(self):
        if not os.path.exists(NOTES_FILE):
            self._write_notes([])

    # ── Internal helpers ──────────────────────────────────────────────────

    def _read_notes(self) -> List[dict]:
        with open(NOTES_FILE, "r", encoding="utf-8") as f:
            _lock_shared(f)
            try:
                return json.load(f)
            finally:
                _unlock(f)

    def _write_notes(self, notes: List[dict]) -> None:
        """Atomic write: write to a temp file then rename."""
        tmp = NOTES_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            _lock_exclusive(f)
            try:
                json.dump(notes, f, indent=2, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno())
            finally:
                _unlock(f)
        os.replace(tmp, NOTES_FILE)

    # ── CRUD ──────────────────────────────────────────────────────────────

    def create(self, data: NoteCreate) -> dict:
        notes = self._read_notes()
        now = datetime.now(timezone.utc).isoformat()
        note = {
            "id": str(uuid.uuid4()),
            "title": data.title,
            "content": data.content,
            "tags": [t.strip().lower() for t in data.tags],
            "created_at": now,
            "updated_at": now,
        }
        notes.append(note)
        self._write_notes(notes)
        return note

    def get_all(self) -> List[dict]:
        notes = self._read_notes()
        return sorted(notes, key=lambda n: n["updated_at"], reverse=True)

    def get_by_id(self, note_id: str) -> Optional[dict]:
        return next((n for n in self._read_notes() if n["id"] == note_id), None)

    def update(self, note_id: str, data: NoteUpdate) -> Optional[dict]:
        notes = self._read_notes()
        for note in notes:
            if note["id"] == note_id:
                if data.title is not None:
                    note["title"] = data.title
                if data.content is not None:
                    note["content"] = data.content
                if data.tags is not None:
                    note["tags"] = [t.strip().lower() for t in data.tags]
                note["updated_at"] = datetime.now(timezone.utc).isoformat()
                self._write_notes(notes)
                return note
        return None

    def delete(self, note_id: str) -> bool:
        notes = self._read_notes()
        new_notes = [n for n in notes if n["id"] != note_id]
        if len(new_notes) == len(notes):
            return False
        self._write_notes(new_notes)
        return True

    def search(self, tag: str = "", keyword: str = "") -> List[dict]:
        notes = self._read_notes()
        tag = tag.strip().lower()
        keyword = keyword.strip().lower()

        results = []
        for note in notes:
            tag_match = (not tag) or (tag in note["tags"])
            kw_match = (not keyword) or (
                keyword in note["title"].lower()
                or keyword in note["content"].lower()
                or any(keyword in t for t in note["tags"])
            )
            if tag_match and kw_match:
                results.append(note)

        return sorted(results, key=lambda n: n["updated_at"], reverse=True)