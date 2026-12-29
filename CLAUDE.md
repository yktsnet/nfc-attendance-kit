# CLAUDE.md

## Commands

- Test: `nix-shell -p python3 python3Packages.pytest --run "pytest"` (pythonpath=. is already set in pytest.ini)
- Syntax check: `python -m py_compile lib/payroll_calc.py` (per changed file)
- **Do not run `pip install` directly**. Get dependencies such as pytest with `nix-shell -p`

## Architecture essentials

- An NFC reader (RC-S300 / PC/SC) reads a card's UID, and `config/attendance/uid_map.json` links it to an employee.
- `core/` has the 3 entry points: `attendance_reader.py` (clocking), `attendance_discord.py` (Discord notification), `attendance_payroll.py` (payroll calculation and GAS sync).
- `lib/` is the shared logic: rule evaluation, clocking storage, payroll calculation, GAS integration, JST time.
- Settings are the `.env` files and JSON under `config/`. `.gitignore` already excludes secret values.
- Runtime state (clocking logs, cache) is saved in `state/` (gitignored).
- `gas/` is Google Apps Script (spreadsheet integration). Independent of Python.

## Conventions

- Handle times in JST through `lib/time_jst.py`.
- Read settings with `lib/env_loader.py`. Commit templates with `.example` appended, and gitignore the real values.
- Do not make tests depend on the NFC reader, Discord or GAS.
- Integrate with GAS only over HTTP from `lib/gas_sync.py`.

## Guarantees

Write each promise made by the public functions, classes and methods of `lib/attendance_rules.py`, `lib/attendance_store.py` and `lib/payroll_calc.py`, including their return values, raised exceptions and log output, as `# Guarantee: <one English sentence>` right before the test that enforces it. Functions and methods starting with an underscore, the entry points in `core/`, `gas/`, the behavior of hardware such as the NFC reader, and operations checked by hand are not guarantees.

- Before adding, changing or removing a guarantee, put the English sentence and its Japanese translation in the issue's 保証 section and get the user's approval
- After editing the comments, regenerate `docs/guarantees.md` with `python3 .claude/scripts/guarantees.py list --write`. Do not edit it by hand
- Before committing, run `gh issue view <N> --json body --jq .body | python3 .claude/scripts/guarantees.py changed --approved` and ask the user about every guarantee it reports, because none of them was approved. If you touched a test without changing its promise, list the guarantee with the reason under `- 触れただけの保証:` in the issue's 保証 section. Without an issue, run `changed` alone

## 検証手段

- `nix-shell -p python3 python3Packages.pytest --run "pytest"`
- `python -m py_compile` on the changed `.py`
- The user checks running `core/` and the NFC hardware behavior
