import os
import sys
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite://"  # tests never touch Postgres
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
