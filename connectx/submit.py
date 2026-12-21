"""Submit submission.py to the ConnectX competition.

Needs a Kaggle API token (kaggle.json with {"username": ..., "key": ...}) from
https://www.kaggle.com/settings -> "Create New Token", either at
~/.kaggle/kaggle.json or in $KAGGLE_USERNAME / $KAGGLE_KEY.

    python submit.py --message "alpha-beta v1"
    python submit.py --dry-run
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
COMPETITION = "connectx"
SUBMISSION = HERE / "submission.py"


def credentials():
    user = os.environ.get("KAGGLE_USERNAME")
    key = os.environ.get("KAGGLE_KEY")
    if user and key:
        return user, key
    cfg = pathlib.Path(os.environ.get("KAGGLE_CONFIG_DIR", pathlib.Path.home() / ".kaggle"))
    jf = cfg / "kaggle.json"
    if jf.exists():
        data = json.loads(jf.read_text())
        return data.get("username"), data.get("key")
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--message", default="alpha-beta threat search")
    ap.add_argument("--file", default=str(SUBMISSION))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not pathlib.Path(args.file).exists():
        sys.exit("build the submission first: python make_submission.py")

    user, key = credentials()
    if not (user and key):
        sys.exit(
            "No Kaggle credentials found.\n"
            "  1. kaggle.com -> Settings -> Create New Token (downloads kaggle.json)\n"
            "  2. put it at ~/.kaggle/kaggle.json\n"
            "  3. or export KAGGLE_USERNAME=... KAGGLE_KEY=...\n"
            "Alternatively use the GitHub Actions workflow (.github/workflows/kaggle-connectx.yml)\n"
            "with KAGGLE_USERNAME / KAGGLE_KEY repository secrets."
        )

    cmd = [sys.executable, "-m", "kaggle", "competitions", "submit",
           "-c", COMPETITION, "-f", args.file, "-m", args.message]
    print(" ".join(cmd))
    if args.dry_run:
        print("dry run: credentials found for", user)
        return
    env = dict(os.environ, KAGGLE_USERNAME=user, KAGGLE_KEY=key)
    sys.exit(subprocess.call(cmd, env=env))


if __name__ == "__main__":
    main()
