"""
WSGI entry point for Gunicorn
"""

import os
import sys

# Add the app directory to the Python path
sys.path.insert(0, '/app')

# Set a minimal config to avoid loading complex modules during startup
os.environ['MINIMAL_STARTUP'] = 'true'

from photosight.api.app import create_app

# Create the Flask app instance
app = create_app()

if __name__ == "__main__":
    # This is only for development, production uses gunicorn
    app.run(debug=False, host='0.0.0.0', port=8000)