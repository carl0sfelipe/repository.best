import sys
from pathlib import Path

# The package lives in src/ (flat layout), like the sibling repos.
sys.path.insert(0, str(Path(__file__).parent / "src"))
