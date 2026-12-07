"""Private hosted entry point."""
from app import app
from nlp.staging_access import install_staging_gate

install_staging_gate(app)
