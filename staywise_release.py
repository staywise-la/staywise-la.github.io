"""Stable v30 entry point for the team's Python backend."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'modules/1_search'))
from integrated_search.engine import IntegratedSearch
def load_search(progress=None):
    return IntegratedSearch(ROOT/'data/processed/search/serving_integrated_v30',ROOT/'data/models/minilm-local',progress)
