# L02 - Banking Transaction State Engine
Python 3.10+; DuckDB; pytest. Run from repository root.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m src.pipeline --inspect
python -m pytest -q
```
Initially only raw inspection/count test should succeed; missing output views are intentional. Implement SQL files in numerical order. Read docs/CONTRACT.md before coding. Python is orchestration only. No Codex during independent implementation.

```sh
python -m src.pipeline
python -m pytest -q
```
Submit SQL, Python, tests, three CSV outputs, DESIGN.md, TEST_RESULTS.md with commands and actual logs, and Git commit hash. Add tests beyond public starter tests. Never claim unexecuted tests passed. Use synthetic data only.
