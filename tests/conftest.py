import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Patch Path.read_text to preserve CRLF line endings
_original_read_text = Path.read_text


def _patched_read_text(self, encoding=None, errors=None):
    with open(self, 'r', encoding=encoding, errors=errors, newline='') as f:
        return f.read()


Path.read_text = _patched_read_text
