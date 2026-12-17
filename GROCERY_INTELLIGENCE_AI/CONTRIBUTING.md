# Contributing to GROCERY INTELLIGENCE AI

Thank you for your interest in contributing to **GROCERY INTELLIGENCE AI**.

## Development Workflow

1. Fork the repository and create a feature branch from `main`.
2. Create and activate a Python virtual environment (`python -m venv .venv`).
3. Install dependencies: `pip install -r requirements.txt`.
4. Ensure any new business rules or data transformations include type hints, docstrings, and unit tests under `tests/`.
5. Run the full automated test suite before opening a pull request:
   ```powershell
   pytest tests -v
   ```

## Code Quality Standards

- Keep domain logic inside `src/` and UI layout inside `pages/`.
- Never commit `.env` files, credentials, API keys, or local `.db` runtime snapshots.
- Preserve strict chronological validation in forecasting modules (never introduce future data leakage).
- Label any demonstration datasets clearly as synthetic.
