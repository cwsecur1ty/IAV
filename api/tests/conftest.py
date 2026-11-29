import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
REPO = API_DIR.parent
sys.path.insert(0, str(API_DIR))
