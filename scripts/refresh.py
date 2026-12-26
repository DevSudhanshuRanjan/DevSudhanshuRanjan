"""Refresh the profile's public stats from LeetCode and GitHub. Run with Python 3.10+."""

import base64
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree

USER = "DevSudhanshuRanjan"
ASSETS = Path(__file__).resolve().parents[1] / "assets"
DAY = timedelta(days=1)
TEAL = "#57e7d5"
WHITE = "#f4fbff"
MUTED = "#b1c9da"
CONTEST_BADGES = {"Knight": "knight.png", "Guardian": "guardian.png"}


def request(url, payload=None):
    headers = {"User-Agent": "Profile-README-stats/1.0", "Accept-Language": "en-US"}
    body = None
    if payload:
        headers.update({"Content-Type": "application/json", "Referer": f"https://leetcode.com/u/{USER}/"})
        body = json.dumps(payload).encode()
    with urlopen(Request(url, data=body, headers=headers), timeout=25) as response:
        return response.read().decode()


def leetcode(today):
    offset = 52 * 7 + (today.weekday() + 1) % 7
    # The first week of January can still show a few days from two years ago.
    first_year = (today - offset * DAY).year
    query = """
        query Profile($user: String!, $year: Int!, $prior: Int!, $first: Int!, $extra: Boolean!) {
          matchedUser(username: $user) {
            submitStatsGlobal { acSubmissionNum { difficulty count } }
            current: userCalendar(year: $year) { submissionCalendar }
            previous: userCalendar(year: $prior) { submissionCalendar }
            earliest: userCalendar(year: $first) @include(if: $extra) { submissionCalendar }
          }
          userContestRanking(username: $user) { rating topPercentage badge { name } }
        }
    """
    data = json.loads(request("https://leetcode.com/graphql/", {
        "query": query,
        "variables": {"user": USER, "year": today.year, "prior": today.year - 1,
                      "first": first_year, "extra": first_year < today.year - 1}
    }))
    if data.get("errors"):
        raise ValueError("LeetCode rejected the profile query")
    user = data["data"]["matchedUser"]
    ranking = data["data"]["userContestRanking"]
    rating = round(ranking["rating"])
    top = float(ranking["topPercentage"])
    solved = next(item["count"] for item in user["submitStatsGlobal"]["acSubmissionNum"]
                  if item["difficulty"] == "All")
    if not (rating > 0 and 0 < top <= 100 and solved > 0):
        raise ValueError("Incomplete contest or submission stats")

    counts = {}
    for period in ("earliest", "previous", "current"):
        if period == "earliest" and first_year >= today.year - 1:
            continue
        for ts, count in json.loads(user[period]["submissionCalendar"]).items():
            day = datetime.fromtimestamp(int(ts), timezone.utc).date()
            counts[day] = int(count)
    if not counts or min(counts.values()) < 0:
        raise ValueError("Incomplete LeetCode submission calendar")

    # Show the same Sunday-first, 53-week window as GitHub. Each day's shade
    # represents 0, 1, 2–3, 4–7 or 8+ submissions, including repeated attempts.
    dates = (today - i * DAY for i in range(offset + 1))
    levels = {d: min(4, counts.get(d, 0).bit_length()) for d in dates}
    return rating, solved, top, levels, ranking["badge"]


def contest_badge(badge):
    # A null badge means no active rank. The committed card remembers the last
    # rank across runners. Knight was earned before automated tracking began.
    if badge is None:
        card = ASSETS / "leetcode.svg"
        name = ElementTree.parse(card).getroot().get("data-contest-badge") if card.exists() else None
        name = name or "Knight"
    else:
        name = badge["name"]
    if name not in CONTEST_BADGES:
        raise ValueError("Unrecognized LeetCode contest badge")
    return name


class Calendar(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "td" and "data-date" in attrs and "data-level" in attrs:
            self.days[date.fromisoformat(attrs["data-date"])] = int(attrs["data-level"])


def github():
    html = request(f"https://github.com/users/{USER}/contributions")
    heading = re.search(r"([\d,]+)\s+contributions?\s+in the last year", html)
    calendar = Calendar()
    calendar.feed(html)
    days = calendar.days
    if (not heading or not 365 <= len(days) <= 371
            or max(days) - min(days) != (len(days) - 1) * DAY
            or not set(days.values()) <= set(range(5))):
        raise ValueError("Unrecognized GitHub contribution calendar")
    return int(heading[1].replace(",", "")), days


def label(x, y, value, size, color=WHITE, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{value}</text>')


def save(name, title, small, parts, *, rank=None):
    w, h = (192, 355) if small else (416, 228)
    name = name + ("-mobile.svg" if small else ".svg")
    metadata = f' data-contest-badge="{rank}"' if rank else ""
    svg = "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img"{metadata}>',
        f'<title>{title}</title>',
        f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="16" fill="#081e32" stroke="#1b4357"/>',
        '<g font-family="Arial, Helvetica, sans-serif">',
        *parts,
        "</g></svg>\n",
    ])
    ElementTree.fromstring(svg)
    target = ASSETS / name
    if not target.exists() or target.read_text(encoding="utf-8") != svg:
        target.write_text(svg, encoding="utf-8", newline="\n")
    print(f"{name} - {title}")


# Simple Icons v16.41.0 (CC0). LeetCode's original award images live in assets/badges.
GITHUB = "M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"
LEETCODE = "M13.483 0a1.374 1.374 0 0 0-.961.438L7.116 6.226l-3.854 4.126a5.266 5.266 0 0 0-1.209 2.104 5.35 5.35 0 0 0-.125.513 5.527 5.527 0 0 0 .062 2.362 5.83 5.83 0 0 0 .349 1.017 5.938 5.938 0 0 0 1.271 1.818l4.277 4.193.039.038c2.248 2.165 5.852 2.133 8.063-.074l2.396-2.392c.54-.54.54-1.414.003-1.955a1.378 1.378 0 0 0-1.951-.003l-2.396 2.392a3.021 3.021 0 0 1-4.205.038l-.02-.019-4.276-4.193c-.652-.64-.972-1.469-.948-2.263a2.68 2.68 0 0 1 .066-.523 2.545 2.545 0 0 1 .619-1.164L9.13 8.114c1.058-1.134 3.204-1.27 4.43-.278l3.501 2.831c.593.48 1.461.387 1.94-.207a1.384 1.384 0 0 0-.207-1.943l-3.5-2.831c-.8-.647-1.766-1.045-2.774-1.202l2.015-2.158A1.384 1.384 0 0 0 13.483 0zm-2.866 12.815a1.38 1.38 0 0 0-1.38 1.382 1.38 1.38 0 0 0 1.38 1.382H20.79a1.38 1.38 0 0 0 1.38-1.382 1.38 1.38 0 0 0-1.38-1.382z"
COLORS = ["#18374e", "#126572", "#11948f", "#2fb4a7", TEAL]


def header(name, small):
    path, color = (LEETCODE, "#ffae42") if name == "LeetCode" else (GITHUB, WHITE)
    x = 13 if small else 21
    return [
        f'<path transform="translate({x} 16)" fill="{color}" d="{path}"/>',
        label(x + 32, 36, name, 21 if small else 23, WHITE, 700),
    ]


def award(filename, x, y, size):
    png = (ASSETS / "badges" / filename).read_bytes()
    icon = base64.b64encode(png).decode("ascii")
    return (f'<image x="{x}" y="{y}" width="{size}" height="{size}" '
            f'href="data:image/png;base64,{icon}"/>')


def heatmap(days, small):
    start = min(days)
    start -= DAY * ((start.weekday() + 1) % 7)
    pitch, columns, left, top = (6, 27, 16, 219) if small else (7, 53, 23, 159)
    parts = ['<path stroke="#244257" d="M13 187h166"/>' if small else
             '<path stroke="#244257" d="M22 127h372"/>']
    last_label = {}
    for day, level in sorted(days.items()):
        week, row = divmod((day - start).days, 7)
        block, column = divmod(week, columns)
        x = left + pitch * column
        y0 = top + block * 71
        if day.day == 1:
            # Leave room for full month labels when the grid wraps on phones.
            tx = min(x, 157 if small else 377)
            if tx - last_label.get(block, -50) >= (22 if small else 25):
                parts.append(label(tx, y0 - 7, day.strftime("%b"), 10 if small else 11, MUTED))
                last_label[block] = tx
        parts.append(f'<rect x="{x}" y="{y0 + row * pitch}" width="{pitch-1}" height="{pitch-1}" '
                     f'rx="1" fill="{COLORS[level]}"/>')
    return parts


def render_leetcode():
    rating, solved, top, days, badge = leetcode(datetime.now(timezone.utc).date())
    rank = contest_badge(badge)
    icon = CONTEST_BADGES[rank]
    caption = rank if badge is not None else f"Former {rank}"
    title = (f"LeetCode | {rating:,} rating | {solved} solved | Top {top:.2f}% | "
             f"{caption} | 365 Days badge | Submissions over the last year")
    for small in (False, True):
        parts = header("LeetCode", small)
        if small:
            parts += [
                award(icon, 25, 52, 47),
                award("365-days.png", 119, 52, 47),
                label(48, 114, rank if badge is not None else f"Past {rank}", 12, MUTED, anchor="middle"),
                label(143, 114, "365 Days", 12, MUTED, anchor="middle"),
            ]
        else:
            parts += [
                label(22, 59, f"{caption} · 365 Days badge", 14, MUTED),
                award(icon, 284, 10, 52),
                award("365-days.png", 345, 10, 52),
            ]
        stats = [(f"{rating:,}", "Rating"), (f"{solved:,}", "Solved"), (f"{top:.2f}%", "Top" if small else "Top worldwide")]
        for i, (value, metric) in enumerate(stats):
            x = (34, 94, 155)[i] if small else (62, 208, 349)[i]
            y = 150 if small else 94
            parts.append(label(x, y, value, 17 if small else 25, TEAL if i == 1 else WHITE, 700, "middle"))
            parts.append(label(x, y + 19, metric, 12 if small else 14, MUTED, anchor="middle"))
        save("leetcode", title, small, parts + heatmap(days, small), rank=rank)


def render_github():
    total, days = github()
    title = f"GitHub | {total:,} contributions in the last year"
    for small in (False, True):
        parts = header("GitHub", small)
        if small:
            parts += [
                label(96, 90, f"{total:,}", 38, TEAL, 700, "middle"),
                label(96, 111, "Contributions", 15, WHITE, 700, "middle"),
                label(96, 130, "in the last year", 13, MUTED, anchor="middle"),
            ]
            x, y = 96, 161
        else:
            parts += [
                label(22, 59, "Contributions in the last year", 14, MUTED),
                label(22, 107, f"{total:,}", 40, TEAL, 700),
            ]
            x, y = 320, 95
        parts.append(label(x - 39, y + 5, "Less", 12, MUTED, anchor="end"))
        for i, color in enumerate(COLORS):
            parts.append(f'<rect x="{x-32 + i*13}" y="{y-5}" width="10" height="10" rx="2" fill="{color}"/>')
        parts.append(label(x + 37, y + 5, "More", 12, MUTED))
        save("activity", title, small, parts + heatmap(days, small))


if __name__ == "__main__":
    failed = False
    for refresh in (render_leetcode, render_github):
        try:
            refresh()
        except Exception as error:
            print(f"{refresh.__name__} failed: {error}", file=sys.stderr)
            failed = True
    sys.exit(int(failed))
