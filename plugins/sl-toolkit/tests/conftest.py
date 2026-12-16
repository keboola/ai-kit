"""pytest config for sl-toolkit tests: make scripts/metastore.py importable."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "semantic-layer" / "scripts"))
