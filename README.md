# Zippto Night Owl

**Live dashboard: https://zippto-nightowl-data.streamlit.app** (no login needed)

Start here: the [report](docs/reports/2026-12-27-night-owl-report.pdf), the [CFO memo](docs/reports/2026-12-27-cfo-memo.pdf) (one page, PDF, also the last page of the report), and [where AI helped, how it was checked and where it was wrong](docs/reports/2026-12-27-ai-judgment.md).

## About this public copy

This repository is a copy of a private original, commit by commit, with the same dates and messages. Five things differ:

- **The name and email address** in the details of every commit are the public ones of the same author. The address is a GitHub no-reply address.
- **Two figures are withheld,** because they can describe fewer than 20 customers: the highest number of night orders by a customer, and the orders on the quietest store-night, in total and by city. In `outputs/eda.json`, `outputs/unit_economics.json` and the plans of M2 and M4, the word "withheld" stands in their place. No other number was put there. The line in `nightowl/targets.py` that checks the second figure is left out, so one test in `tests/test_real_data.py` counts 203 such lines and not 204. No official answer uses either figure, and no page shows them.
- **The fingerprints that follow from this** in `outputs/manifest.json` and `nightowl/approved.py` are those of the public versions. The results were calculated with the original code. The calculating code here differs from it only in that one line.
- **Hashes of commits** named in the documents are those of this copy.
- **This section** was added.

If you have the data and run the commands below, your `eda.json` and `unit_economics.json` hold the two figures. The check then reports these two and `manifest.json`, which holds their fingerprints, as not approved.

## Install

You need Python 3.13 on 64-bit Windows or Linux (glibc 2.28 or newer), with an Intel or AMD processor. Run these commands in the project folder, in this order.

On Windows:

```
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install --no-index --require-hashes -r requirements-pip.lock
.venv\Scripts\python -m pip --version
.venv\Scripts\python -m pip install --require-hashes --only-binary :all: -r requirements-dev.lock
.venv\Scripts\python -m pip check
```

On Linux:

```
python3.13 -m venv .venv
.venv/bin/python -m pip install --no-index --require-hashes -r requirements-pip.lock
.venv/bin/python -m pip --version
.venv/bin/python -m pip install --require-hashes --only-binary :all: -r requirements-dev.lock
.venv/bin/python -m pip check
```

1. The second command replaces the pip that comes with Python by the one we tested. Versions below 26.2 have a known weakness that hash checking does not stop ([CVE-2026-13346](https://www.cve.org/CVERecord?id=CVE-2026-13346)). Keep `--no-index`: with it, the old pip asks no package index.
2. The third command must show **pip 26.2.2**. If it does not, stop there. The second command also replaces a newer pip, so that everyone uses the same one. When pip later says that a new release is available, you can ignore it.
3. The fourth command installs the dashboard, the analysis and the tests. For the dashboard alone, use `requirements.lock` instead.
4. The last command must say `No broken requirements found.`

pip refuses any file whose SHA-256 is not the recorded one. On a Mac, on ARM or with another Python version it stops, and there is no other way to install that we have tested. The message may then say that hashes do not match, because no file for that system is recorded. Do not install the packages by name: that skips the check. `requirements.txt` and `requirements-dev.txt` lead to the same lock files.

## Open the dashboard

On Windows:

```
.venv\Scripts\python -m streamlit run hosted_app.py --server.address localhost
```

On Linux, the same with `.venv/bin/python`. Then open http://localhost:8501.

**Keep `--server.address localhost`.** Without it, the server also listens on your network, and other computers there could open the dashboard. The dashboard needs only the files in `outputs/` and `bonus/`, not the raw data.

`hosted_app.py` starts the pages in `streamlit_app.py` and adds two headers that keep other websites from showing the dashboard in a frame. With `streamlit_app.py` in the command instead, the same twelve pages open without those headers.

To host it on Streamlit Community Cloud, choose `hosted_app.py` as the main file and Python 3.13 under "Advanced settings". The address must be `zippto-nightowl-data.streamlit.app`, or the first name of `allowedHosts` in `.streamlit/config.toml` has to be changed first. Section 6 of the [release checklist](docs/release_checklist.md) has the checks that follow.

## Tests that need the raw data

The dataset (v1.1) is private, so it is not in this repository. Without it, pytest skips the tests that work on the real data:

- `tests/test_real_data.py`
- `tests/test_dashboard_real.py`
- `tests/test_page_figures_real.py`
- one test in `tests/test_saved_details.py`, which reads the supplied questions
- one test in `tests/test_bonus.py`, which calculates the bonus results again

A run without the data can therefore pass without checking a single figure against the real data. In all commands below, `python` is that of the environment: `.venv\Scripts\python` on Windows, `.venv/bin/python` on Linux. `python -m pytest -rs` lists what was skipped and why.

To run them, put the nine supplied files in `data/raw/`. Then run these commands in this order, because some tests read the files that they make:

```
python -m nightowl.pipeline clean
python -m nightowl.pipeline economics
python -m nightowl.pipeline answers
python -m nightowl.pipeline experiment
python -m nightowl.pipeline decision
python -m nightowl.pipeline dashboard
```

**These commands rewrite the files in `outputs/`.** Afterwards, check whether they still match the approved versions:

```
python -m nightowl.approved
```

It lists every file as approved or not approved, and ends with exit code 1 if any of them differs.

The results of the two bonus analyses are in `bonus/` and are not part of the approved results. `python -m nightowl.bonus` calculates them again and says whether they are the same.

### On Linux, three files can differ

The approved files were made on Windows. When we ran the commands on Linux, some numbers in `experiment.json` and `fee_decision.json` differed in their last digits, by at most 4 parts in 10 trillion. `manifest.json` holds the fingerprints of those two files, so it changed too. Every conclusion stayed the same.

The check compares exact fingerprints, so it reports these three files as not approved, and the dashboard refuses to show the results. That is intended:

- Do not treat files made on Linux as approved.
- Do not replace the approved files with them, and do not change the fingerprints in `nightowl/approved.py` to get past the check.
- Use the supplied files in `outputs/` for the dashboard. To bring them back in a Git copy, run `git restore outputs/`.

This stays so until a way to get the same files on every system has been reviewed and approved.

### What the tests show

One of the tests compares the experiment with the `outputs/experiment.json` that is there at the time. It shows that the code and that file agree. It does not show that the file is the approved one, which is what the command above is for. Nor does it prove that the result is right, because the same code made both. Three p-values are also compared with a separate calculation from the raw files, which used none of this code.
