"""Road design and construction standards agent."""
import sys
from pathlib import Path

# Project-local packages. Appended, so the active environment keeps priority.
_LIBS = str(Path(__file__).resolve().parents[1] / ".pylibs")
if _LIBS not in sys.path:
    sys.path.append(_LIBS)
