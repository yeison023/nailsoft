"""Punto de entrada para Vercel (función serverless de Python).

Vercel detecta la variable `app` (WSGI) y le envía todas las peticiones
gracias a la regla de reescritura de vercel.json.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402

app = create_app()
