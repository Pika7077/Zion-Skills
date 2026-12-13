"""Install the five Zion skills for Codex or Google Antigravity."""
from pathlib import Path
import sys


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent / ".workbuddy" / "tools"))
    from install_skills import main

    sys.exit(main())
