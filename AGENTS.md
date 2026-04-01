# Repository Guidelines

## Project Structure & Module Organization
`src/aica/` contains the application code. Key modules are `main.py` (startup and workflow wiring), `overlay.py` (capture/edit interactions), `toolbar.py` (floating controls), `worker.py` (AI requests), `config.py` and `prompts.py` (local persistence), and `single_instance.py` (Windows mutex guard). `tests/` holds the pytest suite, with files named `test_<module>.py`. `assets/` stores packaged icons. Root-level `aica.spec`, `aica_onefile.spec`, and `aica_version_info.txt` are build assets; `scripts/` contains PowerShell build helpers. Treat `dist/`, `dist_onefile/`, `build/`, and `__pycache__/` as generated output.

## Build, Test, and Development Commands
- `python .\run_aica.py`: run the app locally from source.
- `python -m compileall src\aica run_aica.py`: quick syntax/import smoke check.
- `pytest tests\test_overlay.py tests\test_compress.py tests\test_prompts.py tests\test_single_instance.py -q`: verified fast regression suite.
- `powershell -ExecutionPolicy Bypass -File .\scripts\build_exe.ps1`: build the Windows `onedir` package.
- `powershell -ExecutionPolicy Bypass -File .\scripts\build_onefile.ps1`: build the single-file Windows executable.

## Coding Style & Naming Conventions
Use 4-space indentation, type hints where practical, and PEP 8 naming: `snake_case` for functions/modules, `PascalCase` for Qt widgets, dialogs, and dataclasses. Keep internal code/comments in English unless matching existing localized content; keep user-facing UI text in Simplified Chinese for consistency. Prefer small helper functions over long event handlers, and keep PyQt signal wiring explicit in `main.py`.

## Testing Guidelines
Use `pytest`. Add tests beside related modules, following `test_<feature>.py` and `test_<behavior>()` naming. Favor logic-level tests over fragile GUI automation. When touching capture, prompt, or packaging flows, run the regression suite above before submitting.

## Commit & Pull Request Guidelines
Recent history uses short Chinese summaries such as `实现打包` and `优化反馈面板`. Follow that pattern: concise, imperative, one change theme per commit. PRs should include a clear description, affected areas, test commands run, and screenshots/GIFs for UI changes. Mention packaging output changes explicitly when touching `.spec`, icons, or version metadata.

## Security & Configuration Tips
Do not hardcode or commit real API keys. Runtime configuration belongs in `~/.aica/config.json`. Preserve the default empty `api_key` in code and document any new config fields in `README.md`.
