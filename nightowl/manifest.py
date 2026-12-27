"""outputs/manifest.json: what each result file was made from.

The results are written by six commands. If the cost sheet or the code changes and only some
of the commands run again, files that do not belong together stand side by side. Each file
alone looks right, so the manifest notes for every one of them:

- its own hash, so that a changed, damaged or old file is noticed;
- its origin: the hashes of the supplied files, the nights, the code and the 12 queries.

Files belong together only if their origins are the same.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

from nightowl.config import SQL_DIR
from nightowl.model import ModelError

MANIFEST_FILE = "manifest.json"
CODE_DIR = Path(__file__).parent
# These modules only show, save or lock results. A change in them changes no saved number.
# The bonuses calculate too, but only what is in bonus/, which this manifest does not list.
NO_CALCULATION = {
    "approved.py",
    "ask.py",
    "bonus.py",
    "dashboard_bonus.py",
    "dashboard_charts.py",
    "dashboard_decision.py",
    "dashboard_experiment.py",
    "dashboard_margins.py",
    "dashboard_quality.py",
    "dashboard_views.py",
    "forecast.py",
    "habit.py",
    "lock.py",
    "manifest.py",
    "publish.py",
    "saved_checks.py",
    "saved_details.py",
    "saved_ranges.py",
    "saved_words.py",
}
ORIGIN_NAMES = {
    "raw_files": "supplied files",
    "nights": "nights",
    "code": "code",
    "queries": "queries",
}


def origin(raw_sha256: dict[str, str], nights: dict[str, str]) -> dict[str, Any]:
    """What a result made now is made from."""
    code = [path for path in CODE_DIR.glob("*.py") if path.name not in NO_CALCULATION]
    return {
        "raw_files": raw_sha256,
        "nights": nights,
        "code": _hash_of([*code, *SQL_DIR.glob("*.sql"), *SQL_DIR.glob("checks/*.sql")]),
        "queries": queries_hash({n: text(query_path(n)) for n in range(1, 13)}),
    }


def query_path(number: int) -> Path:
    return SQL_DIR / f"q{number:02d}.sql"


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def queries_hash(queries: dict[int, str]) -> str:
    return content_hash("\n".join(queries[number] for number in sorted(queries)).encode("utf-8"))


def content_hash(content: bytes) -> str:
    """The same on every computer: Git may write the line ends of Windows into a text file."""
    return hashlib.sha256(content.replace(b"\r\n", b"\n")).hexdigest()


def _hash_of(paths: list[Path]) -> str:
    names = {f"{path.parent.name}/{path.name}": content_hash(path.read_bytes()) for path in paths}
    return content_hash(json.dumps(names, sort_keys=True).encode("utf-8"))


def with_entries(output_dir: Path, files: dict[str, bytes], made_from: dict[str, Any]) -> str:
    """The manifest after these files are written. Entries of other files stay as they are."""
    new = {
        name: {"sha256": content_hash(content), "made_from": made_from}
        for name, content in files.items()
    }
    entries = {**read(output_dir), **new}
    return json.dumps({"files": dict(sorted(entries.items()))}, indent=2) + "\n"


def read(output_dir: Path) -> dict[str, dict[str, Any]]:
    """The entries of the manifest in this folder. None if there is no manifest."""
    path = output_dir / MANIFEST_FILE
    return entries_in(path.read_bytes()) if path.exists() else {}


def entries_in(content: bytes) -> dict[str, dict[str, Any]]:
    """The entries that can be read. A file without one counts as unknown and is refused."""
    try:
        entries = json.loads(content)["files"]
        return {name: entry for name, entry in entries.items() if _is_complete(entry)}
    except (ValueError, LookupError, TypeError, AttributeError):
        return {}


def _is_complete(entry: dict[str, Any]) -> bool:
    made_from = entry["made_from"]
    return (
        isinstance(entry["sha256"], str)
        and set(made_from) == set(ORIGIN_NAMES)
        and all(made_from.values())
        and isinstance(made_from["raw_files"], dict)
    )


def check_origin(
    output_dir: Path, names: tuple[str, ...], made_from: dict[str, Any], advice: str
) -> None:
    """Stop the pipeline if an earlier result has changed, or was made from something else."""
    entries = read(output_dir)
    for name in names:
        if name not in entries:
            raise ModelError(f"{name} is not in {MANIFEST_FILE}; {advice}")
        if content_hash((output_dir / name).read_bytes()) != entries[name]["sha256"]:
            raise ModelError(f"{name} has changed since the pipeline wrote it; {advice}")
        other = differences(entries[name]["made_from"], made_from)
        if other:
            raise ModelError(f"{name} was made from other {other}; {advice}")


def differences(one: dict[str, Any], two: dict[str, Any]) -> str:
    """What differs between two origins, in words. Changed supplied files are named."""
    parts = []
    for key, name in ORIGIN_NAMES.items():
        if one[key] == two[key]:
            continue
        if key == "raw_files":
            both = {**one[key], **two[key]}
            changed = sorted(n for n in both if one[key].get(n) != two[key].get(n))
            name = f"{name} ({', '.join(changed)})"
        parts.append(name)
    return ", ".join(parts)
