"""Start the command-line chat:  python run_cli.py --user asha"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
from transit_helper.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
