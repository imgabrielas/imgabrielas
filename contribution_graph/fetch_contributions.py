"""Add new days from GitHub to contributions.csv (standard library only).

Each run also rechecks the last two weeks, because merged PRs add contributions
to past days. Counts that went up on GitHub are updated. If GitHub shows fewer
than the CSV, the CSV value is kept and a warning is printed.
Today is skipped until it is complete.
"""
import csv
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

USERNAME = os.environ.get("GH_USERNAME", "imgabrielas")
TOKEN = os.environ.get("GH_TOKEN", "")
CSV_PATH = Path(__file__).resolve().parent / "contributions.csv"
FIRST_YEAR = 2026  # year of the first row, for old rows written without a year
RECHECK_DAYS = 14

QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}"""


def parse_date(text):
    if text.count("-") == 1:
        text = f"{text}-{FIRST_YEAR}"
    return datetime.strptime(text, "%d-%b-%Y").date()


def read_csv():
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as file:
        rows = list(csv.reader(file, delimiter=";"))[1:]
    return {parse_date(row[0]): int(row[1]) for row in rows if len(row) == 2 and row[1]}


def write_csv(days):
    with open(CSV_PATH, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file, delimiter=";")
        writer.writerow(["date", "num_contributions"])
        writer.writerows([f"{day:%d-%b-%Y}", count] for day, count in sorted(days.items()))


def fetch_days(start, end):
    variables = {"login": USERNAME, "from": f"{start}T00:00:00Z", "to": f"{end}T23:59:59Z"}
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={"Authorization": f"Bearer {TOKEN}", "User-Agent": USERNAME},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    calendar = payload["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    fetched = {}
    for week in calendar["weeks"]:
        for day in week["contributionDays"]:
            date = datetime.strptime(day["date"], "%Y-%m-%d").date()
            if start <= date <= end:
                fetched[date] = day["contributionCount"]
    return fetched


def main():
    if not TOKEN:
        raise SystemExit("Set GH_TOKEN first.")
    days = read_csv()
    yesterday = datetime.now(timezone.utc).date() - timedelta(days=1)
    start = max(min(days), min(max(days), yesterday - timedelta(days=RECHECK_DAYS - 1)))
    added = updated = lower = 0
    for day, count in sorted(fetch_days(start, yesterday).items()):
        if day not in days:
            days[day] = count
            added += 1
        elif count > days[day]:
            print(f"Updated {day:%d %b %Y}: {days[day]} -> {count}")
            days[day] = count
            updated += 1
        elif count < days[day]:
            print(f"::warning::{day:%d %b %Y}: CSV has {days[day]}, GitHub shows {count}. Kept the CSV value.")
            lower += 1
    print(f"Checked from {start:%d %b %Y}: {added} added, {updated} updated, {lower} lower on GitHub")
    write_csv(days)
    print(f"{CSV_PATH.name}: {len(days)} days, up to {max(days):%d %b %Y}")


if __name__ == "__main__":
    main()