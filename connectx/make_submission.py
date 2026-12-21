"""Build `submission.py` (the file uploaded to Kaggle) from `agent.py`.

Kaggle runs the submitted file in isolation, so the submission must not import
any local module. `agent.py` is the single source of truth (tests import it);
this script produces a standalone copy and appends the aliases Kaggle accepts.

    python make_submission.py
"""
import os
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "agent.py"
DST = HERE / "submission.py"

HEADER = '''"""ConnectX submission - generated from agent.py by make_submission.py.

Submit this file as-is on https://www.kaggle.com/competitions/connectx
(Files are also accepted through the Kaggle API, see connectx/README.md.)
"""
'''

FOOTER = '''

# Kaggle's runner looks for `act` (Simulations API) and accepts `agent` too.
agent = act
'''

if __name__ == "__main__":
    body = SRC.read_text(encoding="utf-8")
    # drop the module docstring of agent.py, keep everything else
    if body.startswith('"""'):
        end = body.index('"""', 3) + 3
        body = body[end:].lstrip("\n")
    DST.write_text(HEADER + body + FOOTER, encoding="utf-8")
    print(f"wrote {DST} ({len(DST.read_text(encoding='utf-8'))} bytes)")
