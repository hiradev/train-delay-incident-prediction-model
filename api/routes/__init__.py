# Generated with Claude (Anthropic) and reviewed by N.W. Hirusha Chamod.
"""HTTP endpoints, grouped by purpose.

    predictions.py   GET /health, GET /model-info, POST /predict      (the core service)
    monitoring.py    GET /monitoring/summary, GET /monitoring/drift   (Task 5vii)
    webapp.py        GET /, /api, /insights, POST /what-if, /demo/*   (the web app)
"""

from . import monitoring, predictions, webapp

ROUTERS = [predictions.router, monitoring.router, webapp.router]
