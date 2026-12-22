#!/bin/sh
# Ensure Python uses the correct path
export PATH="/usr/local/bin:$PATH"

# Debug: Verify if Python sees Uvicorn
python3 -m uvicorn --help >/dev/null 2>&1 || { echo "Error: uvicorn not found"; exit 1; }

if [ "$APP_ENV" = "development" ]; then

    if [ "$DEBUG" = "1" ]; then
        echo "Running FastAPI in Development Mode (with auto-reload)"
        python3 -m uvicorn main:fastapi_app --host 0.0.0.0 --port 8080 --reload  # Runs like Flask dev server
    else
        echo "Starting FastAPI in development mode with Gunicorn (managing Uvicorn workers)"
        python3 -m gunicorn -c "$PWD"/gunicorn.config.py main:fastapi_app
    fi
else
    echo "Starting FastAPI in production mode with Gunicorn"
    python3 -m gunicorn -c "$PWD"/gunicorn.config.py main:fastapi_app
fi
exec "$@"
