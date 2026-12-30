"""One-command real FULL-PAGE controlled extraction corpus, on an unrestricted machine."""
from pathlib import Path
from datetime import datetime, timedelta, timezone
import sys, subprocess
from ingestion import ROOT
now = datetime.now(timezone(timedelta(hours=3)))
out = ROOT/'full_captures'/now.strftime('%Y%m%d_%H%M%S_%f')
out.mkdir(parents=True, exist_ok=False)
bundle = out/'source_bundle.json'
# Three country/requirement tasks, complete pages, no manual selection of relevant sentences.
tasks = ['E01', 'E02', 'E03']
subprocess.run([sys.executable, str(ROOT.parents[1]/'src/ingestion.py'), 'fetch-all', now.date().isoformat(), str(bundle), str(out/'raw'), '--tasks', *tasks], check=True)
subprocess.run([sys.executable, str(ROOT.parents[1]/'src/ingestion.py'), 'prompt', str(bundle), str(out/'prompt.txt')], check=True)
print('OUTPUT:', out)
print('Inspect captured text for access-denied/bot-check pages before sending. Keep the bundle and raw files.')
