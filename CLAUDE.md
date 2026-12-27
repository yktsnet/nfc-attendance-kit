# CLAUDE.md

## Commands

- Test: `nix-shell -p python3 python3Packages.pytest --run "pytest"` (pythonpath=. is already set in pytest.ini)
- Syntax check: `python -m py_compile lib/payroll_calc.py` (per changed file)
- **Do not run `pip install` directly**. Get dependencies such as pytest with `nix-shell -p`

## Architecture essentials

- Reads the UID of a card with an NFC reader (RC-S300 / PC/SC) and links it to an employee in `config/attendance/uid_map.json`.
- `core/` has the 3 entry points: `attendance_reader.py` (clocking), `attendance_discord.py` (Discord notification), `attendance_payroll.py` (payroll calculation and GAS sync).
- `lib/` is the shared logic: rule judgment, clocking storage, payroll calculation, GAS integration, JST time.
- Settings are the `.env` files and JSON under `config/`. Secret values are already excluded with `.gitignore`.
- Runtime state (clocking logs, cache) is saved in `state/` (ignored).
- `gas/` is Google Apps Script (spreadsheet integration). Independent of Python.

## Conventions

- Handle times in JST through `lib/time_jst.py`.
- Read settings with `lib/env_loader.py`. Track templates with `.example` appended, and ignore the real values.
- Do not make tests depend on the NFC reader, Discord or GAS.
- Integrate with GAS only over HTTP from `lib/gas_sync.py`.

## Guarantees

What the public functions, classes and methods of `lib/attendance_rules.py`, `lib/attendance_store.py` and `lib/payroll_calc.py`, along with their return values, raised exceptions and log output, promise is written as `# Guarantee: <one English sentence>` right before the test that holds it. Functions and methods starting with an underscore, the entry points in `core/`, `gas/`, the behavior of hardware such as the NFC reader, and operations checked by hand are not guarantees.

- Before adding, changing or removing a guarantee, put the English sentence and its Japanese translation in the issue's 保証 section and get the user's approval
- After editing the comments, regenerate `docs/guarantees.md` with `python3 .claude/scripts/guarantees.py list --write`. Do not edit it by hand
- Before committing, run `python3 .claude/scripts/guarantees.py changed` and ask the user about any existing guarantee it reports that was not approved

## 検証手段

- `nix-shell -p python3 python3Packages.pytest --run "pytest"`
- `python -m py_compile` on the changed `.py`
- Running `core/` and the NFC hardware behavior are checked by the user
