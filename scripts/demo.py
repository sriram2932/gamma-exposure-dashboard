"""Demo: summary, strike table, profile and chart on the sample chain."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gamma_dashboard import report
from gamma_dashboard.model import load_chain

chain = load_chain(Path(__file__).resolve().parent.parent
                   / "data" / "sample_chain.json")
print(report.summary_text(chain))
print(report.strikes_text(chain))
print(report.ascii_chart(chain))
print(report.profile_text(chain))
