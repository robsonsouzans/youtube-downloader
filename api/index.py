# Ponto de entrada do Vercel: todas as rotas são reescritas para cá (ver vercel.json).
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app  # noqa: E402,F401
