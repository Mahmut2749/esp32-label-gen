"""Allow running the CLI via `python -m esp32_label_gen`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
