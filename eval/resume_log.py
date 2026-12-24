"""Repair only an unterminated JSONL tail before resuming append operations."""

import hashlib
import json
import os
from pathlib import Path


def _backup_tail(path, offset, tail):
    digest = hashlib.sha256(tail).hexdigest()
    backup = path.with_name(f"{path.name}.partial-{offset}-{digest}.bin")
    try:
        with backup.open("xb") as f:
            f.write(tail)
            f.flush()
            os.fsync(f.fileno())
    except FileExistsError:
        pass
    if backup.read_bytes() != tail:
        raise ValueError(f"incomplete-tail backup does not match; log left untouched: {backup}")
    return backup, digest


def prepare_jsonl_append(jsonl_path):
    """Keep complete bytes intact; archive an invalid final fragment first.

    This is tail recovery, not validation or repair of earlier records. A
    complete final JSON value without a line ending only needs a newline.
    """
    path = Path(jsonl_path)
    try:
        stream = path.open("r+b")
    except FileNotFoundError:
        return None

    with stream:
        original = stream.read()
        if not original or original.endswith((b"\n", b"\r")):
            return None
        offset = max(original.rfind(b"\n"), original.rfind(b"\r")) + 1
        tail = original[offset:]
        try:
            if tail.strip():
                json.loads(tail.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            backup, digest = _backup_tail(path, offset, tail)
            expected = original[:offset]
            recovery = {"action": "archive_incomplete_tail", "original_bytes": len(original),
                        "retained_bytes": offset, "tail_sha256": digest,
                        "backup_file": backup.name}
        else:
            expected = original + b"\n"
            recovery = {"action": "append_newline", "original_bytes": len(original)}

        # Refuse to truncate if the source changed while its backup was made.
        current, opened = path.stat(), os.fstat(stream.fileno())
        stream.seek(0)
        if (current.st_dev, current.st_ino) != (opened.st_dev, opened.st_ino) \
                or stream.read() != original:
            raise ValueError("judgment log changed during tail recovery; refusing to modify it")

        if recovery["action"] == "append_newline":
            stream.seek(0, os.SEEK_END)
            stream.write(b"\n")
        else:
            stream.truncate(offset)
        stream.flush()
        os.fsync(stream.fileno())
        stream.seek(0)
        if stream.read() != expected:
            raise OSError("judgment log tail recovery verification failed")
        return recovery
