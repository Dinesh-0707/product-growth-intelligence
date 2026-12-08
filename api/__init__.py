import sys
from pathlib import Path

# Lets uvicorn api.main:app work from a fresh clone without installing the package.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
