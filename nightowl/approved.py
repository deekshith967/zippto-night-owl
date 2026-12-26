"""The approved result files, by their SHA-256. The dashboard shows these and no others.

The manifest says that the files belong together. This says that they are the approved ones, so it
also notices a file that was changed and then signed again.

No program writes the values below, and none may. How to approve new results on purpose is in
docs/reports/2026-12-25-dashboard-data.md, under "To approve new results". To compare the files
with the values, without changing anything: python -m nightowl.approved
"""

import sys
from pathlib import Path

from nightowl.config import OUTPUT_DIR
from nightowl.manifest import content_hash
from nightowl.saved_words import require

# Of the whole file. Only the line ends do not count, because Git may write those of Windows.
APPROVED = {
    "answers.csv": "b73fe0b913579b16e205ec3efb18d9389f1624c173e6289e4ef75f2acd6cf343",
    "answers.json": "4d2e62765e8140a14b9e79aaeb1b33f22ddda7aaf3ae3fe44532b26392e91e73",
    "answers_with_queries.md": "fe97a89ceb9dac58ae796e2935b087a5da5c8dca0baa084fc8f5be790e76183e",
    "dashboard.json": "972955a1823b865a69af80545b290f8a011cde8f7672c2bb2ebed28fdcb084a7",
    "eda.json": "c2f8d3ac44709b8b79e1d08f601adedf2a877e37e0ed05c7c432f2551fbf900e",
    "experiment.json": "86fda4c03ebfcbc9b4fffe3530c0a0031f7d881176a8edc56810fc29c1c07460",
    "fee_decision.json": "fb896ba3cc66ed8b826bdb425de9ef78bc984123f4e716dc699d6592addffb88",
    "manifest.json": "4cd30e8aa8ec035ce556e292111e3fb54452d561d9e5ee273dd1d9b4f79f83c5",
    "reconciliation.md": "4a630d5e9025045e0708a6297d5b46ecb07f12c11988d4f6b269967fcf41d9b5",
    "unit_economics.json": "72c3786648998396d1d48448967cdb2eaa8104ac172cf2a221dd6063b5c36894",
}
# No results: the local review page, which Git ignores, and files that Windows and macOS add.
NO_RESULTS = {"m2_review.html", "desktop.ini", "Thumbs.db", ".DS_Store"}
OTHERS = "these result files are not the approved ones"


def check_approved(files: dict[str, bytes], folder: Path) -> None:
    """Every approved file is there and unchanged, and no other file lies beside them."""
    found = {name: content_hash(content) for name, content in files.items()}
    require(
        {name: found.get(name) == expected for name, expected in APPROVED.items()},
        OTHERS,
    )
    require(
        dict.fromkeys(_unexpected(folder), False),
        "files that nobody approved lie beside the results",
    )


def _unexpected(folder: Path) -> list[str]:
    beside = [path for path in folder.iterdir() if path.name not in APPROVED]
    return sorted(path.name for path in beside if path.name not in NO_RESULTS or path.is_dir())


def main() -> int:
    """Show each file and its SHA-256. A person decides what is approved, not this command."""
    wrong = []
    for name, expected in APPROVED.items():
        path = OUTPUT_DIR / name
        found = content_hash(path.read_bytes()) if path.is_file() else "missing"
        if found == expected:
            print(f"  approved  {found}  {name}")
        else:
            wrong.append(f"NOT APPROVED  {found}  {name}")
    if OUTPUT_DIR.is_dir():
        wrong += [f"NOT APPROVED  not expected here  {name}" for name in _unexpected(OUTPUT_DIR)]
    for line in wrong:
        print(line)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
