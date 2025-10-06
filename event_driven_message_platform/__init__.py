# Expose the Flask application factory and db at the package level
from .app import create_app, db  # noqa: F401
