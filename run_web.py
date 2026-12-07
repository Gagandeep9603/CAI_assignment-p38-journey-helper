"""Start the web chat UI:  python run_web.py  then open http://127.0.0.1:8000"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
from transit_helper.server import main  # noqa: E402

if __name__ == "__main__":
    main()
