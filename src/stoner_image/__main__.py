"""Provide the module entry point for Stoner Image.

Running ``python -m stoner_image`` starts the same application as the installed
``stoner-image`` command.
"""

from .app import main

if __name__ == "__main__":
    raise SystemExit(main())
