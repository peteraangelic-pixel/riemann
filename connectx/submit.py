"""Submit submission.py to the ConnectX competition.

Credentials (first match wins), mirroring how the other competition
workflows in this account submit (see e.g. Pokemon's kaggle_submit.yml):
  1. $KAGGLE_API_TOKEN                     (modern Kaggle API token)
  2. $KAGGLE_USERNAME + $KAGGLE_KEY        (legacy pair)
  3. ~/.kaggle/access_token                (token file)
  4. ~/.kaggle/kaggle.json                 ({"username": ..., "key": ...})

In CI the GitHub Actions workflow writes these from the repository secrets
of the same names and then calls this script.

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
    """Return (username, key, token); unused fields are None."""
    token = os.environ.get("KAGGLE_API_TOKEN")
    if token:
        return None, None, token
    user = os.environ.get("KAGGLE_USERNAME")
    key = os.environ.get("KAGGLE_KEY")
    if user and key:
        return user, key, None
    cfg = pathlib.Path(os.environ.get("KAGGLE_CONFIG_DIR", pathlib.Path.home() / ".kaggle"))
    at = cfg / "access_token"
    if at.exists():
        token = at.read_text().strip()
        if token:
            return None, None, token
    jf = cfg / "kaggle.json"
    if jf.exists():
        data = json.loads(jf.read_text())
        return data.get("username"), data.get("key"), None
    return None, None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--message", default="alpha-beta threat search")
    ap.add_argument("--file", default=str(SUBMISSION))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not pathlib.Path(args.file).exists():
        sys.exit("build the submission first: python make_submission.py")

    user, key, token = credentials()
    if not token and not (user and key):
        sys.exit(
            "No Kaggle credentials found.\n"
            "  1. kaggle.com -> Settings -> Create New Token\n"
            "  2. export KAGGLE_API_TOKEN=... (or KAGGLE_USERNAME=... KAGGLE_KEY=...)\n"
            "  3. or put the token at ~/.kaggle/access_token\n"
            "Alternatively use the GitHub Actions workflow (.github/workflows/kaggle-connectx.yml),\n"
            "which reads the KAGGLE_API_TOKEN / KAGGLE_USERNAME / KAGGLE_KEY repository secrets."
        )

    cmd = [sys.executable, "-m", "kaggle", "competitions", "submit",
           "-c", COMPETITION, "-f", args.file, "-m", args.message]
    print(" ".join(cmd))
    if args.dry_run:
        print("dry run: credentials found (" + ("API token" if token else "username/key") + ")")
        return
    env = dict(os.environ)
    if token:
        env["KAGGLE_API_TOKEN"] = token
    if user and key:
        env["KAGGLE_USERNAME"] = user
        env["KAGGLE_KEY"] = key
    sys.exit(subprocess.call(cmd, env=env))


if __name__ == "__main__":
    main()
