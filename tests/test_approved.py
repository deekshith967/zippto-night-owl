"""Only the approved result files are shown: no other content, no missing and no extra file."""

import hashlib
import shutil

import pytest

from nightowl import approved, pipeline
from nightowl import dashboard_views as views
from nightowl.config import OUTPUT_DIR, PROJECT_ROOT
from tests.conftest import approve, sign

pytestmark = pytest.mark.skipif(
    not (OUTPUT_DIR / "manifest.json").exists(), reason="outputs/manifest.json is missing"
)
NAMES = sorted(approved.APPROVED)


@pytest.fixture
def folder(tmp_path):
    for name in NAMES:
        shutil.copyfile(OUTPUT_DIR / name, tmp_path / name)
    return tmp_path


def test_the_approved_files_are_all_results_of_the_pipeline():
    assert set(NAMES) == set(pipeline.RESULT_FILES) - {"m2_review.html"}
    assert set(NAMES) == set(views.FILES)
    assert len(NAMES) == 10


@pytest.mark.parametrize("name", NAMES)
def test_the_saved_files_have_the_approved_sha256(name):
    content = (OUTPUT_DIR / name).read_bytes().replace(b"\r\n", b"\n")
    assert approved.APPROVED[name] == hashlib.sha256(content).hexdigest()


def test_the_approved_files_load(folder):
    views.load(folder)


@pytest.mark.parametrize("name", NAMES)
def test_one_more_space_is_refused_even_if_the_files_are_signed_again(folder, name):
    """Nothing else can notice it in most files, so this tests the comparison itself."""
    path = folder / name
    path.write_bytes(path.read_bytes() + b" ")
    if name != "manifest.json":
        sign(folder)
    files = {file: (folder / file).read_bytes() for file in NAMES}
    changed = {name, "manifest.json"}
    with pytest.raises(ValueError, match="^these result files are not the approved") as error:
        approved.check_approved(files, folder)
    assert set(str(error.value).split(": ")[1].split(", ")) == changed
    with pytest.raises(ValueError):
        views.load(folder)


@pytest.mark.parametrize("name", sorted(set(NAMES) - {"answers.csv"}))
def test_the_app_compares_the_files_too(folder, name):
    """Of the changes above, all but the one in the CSV file get as far as the last check."""
    path = folder / name
    path.write_bytes(path.read_bytes() + b" ")
    if name != "manifest.json":
        sign(folder)
    with pytest.raises(ValueError, match="^these result files are not the approved ones: "):
        views.load(folder)


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("place", [0, 40, 63])
def test_every_character_of_the_value_counts(folder, monkeypatch, name, place):
    value = approved.APPROVED[name]
    other = value[:place] + ("0" if value[place] != "0" else "1") + value[place + 1 :]
    monkeypatch.setattr(approved, "APPROVED", {**approved.APPROVED, name: other})
    with pytest.raises(ValueError, match=f"^these result files are not the approved ones: {name}$"):
        views.load(folder)


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("ending", [b"\r", b"\r\r\n", b"\n\r"])
def test_other_line_ends_are_a_change(folder, name, ending):
    files = {file: (folder / file).read_bytes() for file in NAMES}
    files[name] = files[name].replace(b"\r\n", b"\n").replace(b"\n", ending)
    with pytest.raises(ValueError, match=f"^these result files are not the approved ones: {name}$"):
        approved.check_approved(files, folder)


@pytest.mark.parametrize("name", NAMES)
def test_a_missing_file_is_refused(folder, name):
    files = {file: (folder / file).read_bytes() for file in NAMES if file != name}
    with pytest.raises(ValueError, match=f"^these result files are not the approved ones: {name}$"):
        approved.check_approved(files, folder)
    (folder / name).unlink()
    with pytest.raises(FileNotFoundError):
        views.load(folder)


@pytest.mark.parametrize("name", ["new.json", "answers (1).csv", "answers.json.bak", "ANSWERS.old"])
def test_a_file_that_nobody_approved_is_refused(folder, name):
    (folder / name).write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="^files that nobody approved lie beside the results: "):
        views.load(folder)


def test_a_folder_that_nobody_approved_is_refused(folder):
    (folder / "more").mkdir()
    with pytest.raises(ValueError, match="^files that nobody approved lie .*: more$"):
        views.load(folder)


def test_files_that_are_no_results_do_not_matter(folder):
    """The local review page, and what Windows and macOS leave behind. No page reads them."""
    assert {"m2_review.html", "desktop.ini", "Thumbs.db", ".DS_Store"} == approved.NO_RESULTS
    assert "m2_review.html" in (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    for name in approved.NO_RESULTS:
        (folder / name).write_text("", encoding="utf-8")
    views.load(folder)


@pytest.mark.parametrize("name", sorted(approved.NO_RESULTS))
def test_a_folder_with_such_a_name_is_refused(folder, name):
    (folder / name).mkdir()
    with pytest.raises(ValueError, match=f"^files that nobody approved lie .*: {name}$"):
        views.load(folder)


@pytest.mark.parametrize("name", NAMES)
def test_line_ends_of_windows_are_no_change(folder, name):
    path = folder / name
    path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    views.load(folder)


def test_the_command_compares_and_changes_nothing(folder, monkeypatch, capsys):
    """Also if a file is not approved: no program may approve it."""
    monkeypatch.setattr(approved, "OUTPUT_DIR", folder)
    source = PROJECT_ROOT / "nightowl" / "approved.py"
    before = source.read_bytes()
    assert approved.main() == 0
    assert capsys.readouterr().out.count("  approved  ") == 10
    path = folder / "eda.json"
    path.write_bytes(path.read_bytes() + b" ")
    (folder / "answers.csv").unlink()
    (folder / "new.json").write_text("{}", encoding="utf-8")
    content = {file.name: file.read_bytes() for file in folder.iterdir()}
    changed = hashlib.sha256(content["eda.json"].replace(b"\r\n", b"\n")).hexdigest()
    assert approved.main() == 1
    lines = capsys.readouterr().out.splitlines()
    assert [line for line in lines if "  approved  " not in line] == [
        "NOT APPROVED  missing  answers.csv",
        f"NOT APPROVED  {changed}  eda.json",
        "NOT APPROVED  not expected here  new.json",
    ]
    assert {file.name: file.read_bytes() for file in folder.iterdir()} == content
    assert source.read_bytes() == before


def test_the_command_also_answers_if_there_are_no_results(tmp_path, monkeypatch, capsys):
    (tmp_path / "eda.json").mkdir()
    for folder in (tmp_path, tmp_path / "nothing"):
        monkeypatch.setattr(approved, "OUTPUT_DIR", folder)
        assert approved.main() == 1
        assert capsys.readouterr().out.count("NOT APPROVED  missing  ") == 10


def test_a_test_can_approve_other_files_only_for_itself(folder, monkeypatch):
    path = folder / "eda.json"
    path.write_bytes(path.read_bytes() + b" ")
    sign(folder)
    with monkeypatch.context() as only_here:
        approve(folder, only_here)
        views.load(folder)
    with pytest.raises(ValueError, match="not the approved ones: eda.json, manifest.json$"):
        views.load(folder)
