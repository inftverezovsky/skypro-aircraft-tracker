"""Strict reads and same-directory atomic JSON replacement."""
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from .errors import StorageError


def read_json(path: Path, *, missing: Any = None) -> Any:
    """Only a genuinely missing file can use the caller's default."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return missing
    except (OSError, ValueError, UnicodeError) as exc:
        raise StorageError(f"Cannot read JSON {path}: {exc}") from exc


def write_json(path: Path, data: Any) -> None:
    """Flush a complete temporary file before replacing the destination."""
    temporary = None
    try:
        content = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         prefix=path.name + ".", suffix=".tmp",
                                         delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except (OSError, ValueError, TypeError) as exc:
        raise StorageError(f"Cannot safely write JSON {path}: {exc}") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
