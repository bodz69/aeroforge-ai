# AeroForge

AeroForge is a Python 3.12 foundation for UAV simulation workflows. Architecture
decisions live in [ADR/](ADR/).

Run the development checks with `bash scripts/ci.sh`. The script installs the
pinned development tools in `.venv` and runs lint, type, import, and unit checks.

Set `AEROFORGE_DATA_DIR` to override the default data directory, `./var`.
Call `aeroforge.logging.configure_logging()` at process startup to emit JSON logs
to standard error.
