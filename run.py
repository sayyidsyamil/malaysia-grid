"""Update the Malaysia grid tracker in one step.

    .venv/bin/python run.py              download new GSO data, recompute, rewrite the README results
    .venv/bin/python run.py --no-fetch   recompute from the data already in data/hourly
    .venv/bin/python run.py --if-due     do nothing unless a new complete month is due (used by the scheduler)
    .venv/bin/python run.py --commit     then commit the refreshed files, and push if a remote is set
"""
import argparse
import datetime as dt
import json
import pathlib
import subprocess
import sys
import traceback

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

import analysis  # noqa: E402
import gso  # noqa: E402
import report  # noqa: E402

METRICS = ROOT / "out" / "metrics.json"
TRACKED = ["data/hourly", "data/tnb_dc_load.csv", "data/tnb_dc_energy.csv", "out/metrics.json", "out/charts",
           "README.md"]


def data_through():
    return json.loads(METRICS.read_text())["data_through"] if METRICS.exists() else None


def due(today):
    """Due from the 2nd of a month until last month is in out/metrics.json."""
    last_month_end = today.replace(day=1) - dt.timedelta(days=1)
    current = data_through()
    return current is None or (today.day >= 2 and dt.date.fromisoformat(current) < last_month_end)


def notify(message):
    if sys.platform == "darwin":
        message = message.replace('"', "'").replace("\\", "/")
        subprocess.run(["osascript", "-e", f'display notification "{message}" with title "Malaysia grid tracker"'],
                       check=False, capture_output=True)


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)


def commit(through):
    git("add", "--", *TRACKED)
    if git("diff", "--cached", "--quiet").returncode == 0:
        return "nothing new to commit"
    done = git("commit", "-m", f"Data through {through}")
    if done.returncode != 0:
        raise RuntimeError("git commit failed: " + (done.stderr or done.stdout).strip())
    if git("remote", "get-url", "origin").returncode != 0:
        return "committed"
    pushed = git("push", "--quiet", "origin", "HEAD")
    if pushed.returncode != 0:
        raise RuntimeError("git push failed: " + pushed.stderr.strip())
    return "committed and pushed"


def main():
    parser = argparse.ArgumentParser(description="Update the Malaysia grid tracker.")
    parser.add_argument("--no-fetch", action="store_true", help="use the data already in data/hourly")
    parser.add_argument("--if-due", action="store_true", help="only run when a new complete month is due")
    parser.add_argument("--commit", action="store_true", help="commit results, and push if a remote is set")
    args = parser.parse_args()
    today = dt.date.today()
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    if args.if_due and not due(today):
        print(f"{stamp} up to date (data through {data_through()})", flush=True)
        return 0
    before = data_through()
    try:
        if not args.no_fetch:
            built = gso.update(today, log=lambda line: None)
            print(f"{stamp} GSO months refreshed: {', '.join(built) or 'none'}", flush=True)
        m = analysis.main()
        report.main(m)
        status = f"data through {m['data_through']}"
        if args.commit:
            status += f", {commit(m['data_through'])}"
        print(f"{stamp} done: {status}", flush=True)
    except Exception as e:
        traceback.print_exc()
        notify(f"Update failed ({type(e).__name__}). Log: ~/Library/Logs/malaysia-grid.log")
        return 1
    if args.if_due and m["data_through"] != before:
        if m["data_centres"]["avg_load_12m_mw"] is None:
            status += ". Add the latest TNB data-centre figure to data/tnb_dc_load.csv"
        notify(f"Updated: {status}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
