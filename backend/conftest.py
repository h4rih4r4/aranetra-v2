from __future__ import annotations

import os
import sys
from pathlib import Path

# Inject testing environment variables
os.environ["ARANETRA_ENV"] = "testing"
os.environ["ARANETRA_API_KEY"] = "aranetra-test-api-key"

BACKEND_ROOT = Path(__file__).resolve().parent
backend_path = str(BACKEND_ROOT)
if backend_path not in sys.path:
    sys.path.insert(0, backend_path)

