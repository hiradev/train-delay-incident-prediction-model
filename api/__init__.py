# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""FastAPI deployment package.

    app.py        creates the FastAPI app and plugs in the routes
    schemas.py    request and response shapes (the serving-time input check)
    service.py    the loaded production model: prepare inputs, score, log
    whatif.py     the "what would change the score?" curves for the web app
    routes/       the HTTP endpoints, grouped by purpose
"""

import sys
from pathlib import Path

# Make "src" importable when the tnr package has not been pip installed (e.g. on Render)
_SRC = str(Path(__file__).resolve().parents[1] / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)
