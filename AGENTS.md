# Repository Guidelines

## Project Structure & Module Organization
- `app.py`: Lambda handler (`lambda_handler`) and core processing helpers for parsing requests, downloading audio, generating LRC, and uploading to S3.
- `tests/test_app.py`: Unit tests for pure helper functions (sanitizing names, timestamp formatting).
- `events/sample-event.json`: Sample payload for local Lambda invocation.
- `template.yaml`: AWS SAM template (API route, runtime, memory/timeout, env vars).
- `requirements.txt`: Runtime dependencies (`boto3`, `yt-dlp`, `openai-whisper`).

## Build, Test, and Development Commands
- `python -m venv .venv` then `.venv\Scripts\Activate.ps1`: Create and activate local environment (PowerShell).
- `pip install -r requirements.txt`: Install app dependencies.
- `pytest -q`: Run unit tests in `tests/`.
- `sam build`: Build the Lambda package from `template.yaml`.
- `sam local invoke KaraokeProcessorFunction --event events/sample-event.json`: Run local function test with the sample event.
- `sam deploy --guided`: First-time guided deployment to AWS.

## Coding Style & Naming Conventions
- Follow PEP 8 with 4-space indentation and readable, small functions.
- Use `snake_case` for functions/variables, `PascalCase` for dataclasses, and uppercase for module-level constants (for example `LOGGER`).
- Prefer explicit type hints (`dict[str, Any]`, `Path`, `tuple[...]`) and standard-library primitives before adding dependencies.
- Keep helpers pure where possible so they remain easy to test.

## Testing Guidelines
- Framework: `pytest`.
- Place tests under `tests/` and name files/functions as `test_*.py` and `test_*`.
- Add tests for every behavior change in parsing, formatting, and error handling paths.
- No strict coverage gate is configured; maintain or improve coverage for touched code.

## Commit & Pull Request Guidelines
- Use concise, imperative commit subjects (history examples: `Initialize repository`, `Create Lambda REST API ...`).
- Keep commits focused; separate refactors from behavior changes.
- PRs should include:
  - clear summary of functional change,
  - test evidence (for example `pytest -q` output),
  - linked issue/ticket if applicable,
  - sample request/response when API contract changes.

## Security & Configuration Tips
- Prefer `TARGET_BUCKET` and `WHISPER_MODEL` environment variables over hardcoding.
- Do not commit AWS credentials, local secrets, or generated media artifacts.
- Validate that source media processing complies with legal/policy requirements before deployment.
