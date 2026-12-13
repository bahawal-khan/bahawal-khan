#!/usr/bin/env python3
"""
Profile art for a GitHub README - pure Python, no dependencies.

Writes into profile-stats/:
  header.svg  - typing-effect banner (Times New Roman): name + rotating roles
  footer.svg  - typing-effect "need help? email me" line
  lang.svg    - animated top-languages bars (all your repos, private included)
  repos.svg   - animated repo-growth line (how many repos you built, month by month)
  rhythm.svg  - animated weekly rhythm (which weekdays you contribute most)

header.svg / footer.svg need no data. The three charts use the GitHub API and
refresh every time the workflow runs.

Usage (Actions): GITHUB_TOKEN=... USERNAME=... python profile_charts.py
Local preview  : python profile_charts.py --demo
"""
import os
import random
import sys
from datetime import date, datetime, timedelta, timezone
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generate_stats import demo_days, fetch_days, gql  # noqa: E402

OUT_DIR = os.environ.get("OUT_DIR", "profile-stats")

# Jupyter notebooks are mostly JSON output, so they swamp the language chart.
EXCLUDE_LANGS = {"Jupyter Notebook"}

GREEN = "#39d353"
SERIF = "'Times New Roman', Times, 'Liberation Serif', 'Nimbus Roman', serif"
SANS = "'Segoe UI', Ubuntu, 'Helvetica Neue', Sans-Serif"

# Times-Roman advance widths (1000 units per em). Times New Roman is metric
# compatible, so these let us place the typing cursor accurately.
_W = {" ": 250, ",": 250, ".": 250, "/": 278, "&": 778, "\u00b7": 250, "-": 333,
      "'": 333, "|": 200, ":": 278, "+": 564, "(": 333, ")": 333, "\u2014": 1000,
      "?": 444, "!": 333}
_W.update({c: 500 for c in "0123456789"})
for _c, _w in zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                  [722, 667, 667, 722, 611, 556, 722, 722, 333, 389, 722, 611, 889,
                   722, 722, 556, 722, 667, 556, 611, 722, 722, 944, 722, 722, 611]):
    _W[_c] = _w
for _c, _w in zip("abcdefghijklmnopqrstuvwxyz",
                  [444, 500, 444, 500, 444, 333, 500, 500, 278, 278, 500, 278, 778,
                   500, 500, 500, 500, 333, 389, 278, 500, 500, 722, 500, 500, 444]):
    _W[_c] = _w


def prefix_widths(text, size):
    out, acc = [0.0], 0.0
    for ch in text:
        acc += _W.get(ch, 500) * size / 1000.0
        out.append(acc)
    return out


def f(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


def kf(v):
    """keyTimes need more precision than coordinates."""
    return f"{min(max(v, 0.0), 1.0):.5f}"


# --------------------------------------------------------------------------- #
# Typing banner
# --------------------------------------------------------------------------- #
def typing_svg(width, height, name, roles, role_y, name_y, name_size, role_size, sub=None,
               sub_y=None, name_begin=0.0):
    """name is typed once; roles are typed, held and erased in a loop."""
    cx = width / 2
    defs, body = [], []
    TYPE, ERASE, HOLD, GAP, LEAD = 0.07, 0.03, 1.8, 0.4, 0.4

    # ---- name (typed once) -------------------------------------------------
    t0 = 0.0
    if name:
        pw = prefix_widths(name, name_size)
        full = pw[-1] * 1.08          # bold is a little wider than regular
        x0 = cx - full / 2
        steps = [pw[i + 1] * 1.08 for i in range(len(name))]
        steps[-1] = full * 1.3          # last step reveals everything
        n = len(name)
        dur = n * TYPE + 0.1
        times = [0] + [i / n for i in range(1, n)]
        vals = [0.0] + steps[:-1]
        # discrete: value k holds from times[k]; final value via freeze
        values = ";".join(f"M{f(x0)},{f(name_y)} h{f(v)}" for v in vals + [steps[-1]])
        key = ";".join(kf(t) for t in times + [1.0])
        defs.append(
            f'<path id="pn" d="M{f(x0)},{f(name_y)} h{f(full * 1.3)}">'
            f'<animate attributeName="d" begin="{f(name_begin)}s" dur="{f(dur)}s" fill="freeze" '
            f'calcMode="discrete" keyTimes="{key}" values="{values}"/></path>'
        )
        body.append(
            f'<text font-family="{SERIF}" font-size="{name_size}" font-weight="700" fill="#e6edf3">'
            f'<textPath href="#pn" xlink:href="#pn">{escape(name)}</textPath></text>'
        )
        t0 = name_begin + dur

    # ---- roles (loop) ------------------------------------------------------
    slots, t = [], LEAD
    for text in roles:
        n = len(text)
        slots.append(dict(text=text, n=n, start=t, erase=t + n * TYPE + HOLD))
        t = t + n * TYPE + HOLD + n * ERASE + GAP
    T = t
    begin = t0 + 0.2
    body.append(f'<g><set attributeName="opacity" to="0" dur="{f(begin)}s"/>')
    for k, s in enumerate(slots):
        text, n = s["text"], s["n"]
        pw = prefix_widths(text, role_size)
        full = pw[-1]
        x0 = cx - full / 2
        ev = [(0.0, 0.0)]
        for i in range(n):                       # typing
            ev.append((s["start"] + i * TYPE + 0.05, pw[i + 1]))
        ev[-1] = (ev[-1][0], full * 1.3)         # fully revealed while holding
        for j in range(n - 1, -1, -1):           # erasing from the end
            ev.append((s["erase"] + (n - 1 - j) * ERASE, pw[j] if j > 0 else 0.0))
        keys = ";".join(kf(e[0] / T) for e in ev)
        vals = ";".join(f"M{f(x0)},{f(role_y)} h{f(e[1])}" for e in ev)
        base_w = full * 1.3 if k == 0 else 0
        defs.append(
            f'<path id="pr{k}" d="M{f(x0)},{f(role_y)} h{f(base_w)}">'
            f'<animate attributeName="d" begin="{f(begin)}s" dur="{f(T)}s" repeatCount="indefinite" '
            f'calcMode="discrete" keyTimes="{keys}" values="{vals}"/></path>'
        )
        body.append(
            f'<text font-family="{SERIF}" font-size="{role_size}" fill="{GREEN}">'
            f'<textPath href="#pr{k}" xlink:href="#pr{k}">{escape(text)}</textPath></text>'
        )
        # cursor
        cev = [(0.0, x0)]
        for i in range(n):
            cev.append((s["start"] + i * TYPE + 0.05, x0 + pw[i + 1]))
        for j in range(n - 1, -1, -1):
            cev.append((s["erase"] + (n - 1 - j) * ERASE, x0 + pw[j]))
        ckeys = ";".join(kf(e[0] / T) for e in cev)
        cvals = ";".join(f(e[1] + 2) for e in cev)
        vis_k = f"0;{kf(s['start'] / T)};{kf((s['erase'] + n * ERASE) / T)}"
        base_vis = "visible" if k == 0 else "hidden"
        base_x = x0 + full + 2
        ch = role_size * 0.95
        body.append(
            f'<g><animate attributeName="opacity" values="1;0" dur="1s" calcMode="discrete" '
            f'repeatCount="indefinite"/>'
            f'<rect x="{f(base_x)}" y="{f(role_y - role_size * 0.78)}" width="2.5" height="{f(ch)}" '
            f'rx="1" fill="{GREEN}" visibility="{base_vis}">'
            f'<animate attributeName="x" begin="{f(begin)}s" dur="{f(T)}s" repeatCount="indefinite" '
            f'calcMode="discrete" keyTimes="{ckeys}" values="{cvals}"/>'
            f'<animate attributeName="visibility" begin="{f(begin)}s" dur="{f(T)}s" repeatCount="indefinite" '
            f'calcMode="discrete" keyTimes="{vis_k}" values="hidden;visible;hidden"/>'
            f'</rect></g>'
        )
    body.append("</g>")

    if sub:
        body.append(
            f'<g><set attributeName="opacity" to="0" dur="{f(t0 + 0.2)}s"/>'
            f'<animate attributeName="opacity" from="0" to="1" begin="{f(t0 + 0.2)}s" dur="0.9s"/>'
            f'<text x="{f(cx)}" y="{f(sub_y)}" text-anchor="middle" font-family="{SERIF}" '
            f'font-size="21" fill="#8b949e">{escape(sub)}</text></g>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(name or roles[0])}">
<defs>
<linearGradient id="gl" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#26a641" stop-opacity="0"/><stop offset=".5" stop-color="#39d353"/><stop offset="1" stop-color="#26a641" stop-opacity="0"/></linearGradient>
<radialGradient id="gg" cx=".5" cy="0" r=".9"><stop offset="0" stop-color="#26a641" stop-opacity=".18"/><stop offset="1" stop-color="#0d1117" stop-opacity="0"/></radialGradient>
{''.join(defs)}
</defs>
<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="14" fill="#0d1117" stroke="#30363d"/>
<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="14" fill="url(#gg)"/>
<rect x="{f(width * 0.2)}" y="1" width="{f(width * 0.6)}" height="2" fill="url(#gl)"/>
{''.join(body)}
</svg>
"""


def make_header():
    return typing_svg(
        820, 250, "Hi, I'm Bahawal Khan",
        ["Full Stack AI/ML Engineer", "Building RAG & Agentic AI Systems",
         "Machine Learning \u00b7 Deep Learning \u00b7 GenAI",
         "Turning ideas into real, usable products"],
        role_y=140, name_y=88, name_size=46, role_size=32,
        sub="Lahore, Pakistan  \u00b7  BSCS Student, University of Lahore", sub_y=205,
    )


def make_footer():
    return typing_svg(
        820, 92, None,
        ["Need guidance or help with anything? I'm here to help.",
         "AI/ML \u00b7 RAG \u00b7 Agentic systems \u00b7 Projects \u00b7 Career",
         "Email me anytime \u2014 happy to point you in the right direction."],
        role_y=56, name_y=0, name_size=0, role_size=25,
    )


# --------------------------------------------------------------------------- #
# Data
# --------------------------------------------------------------------------- #
def fetch_repos(token, login):
    q = """
    query($l:String!,$after:String){
      user(login:$l){
        repositories(first:100, after:$after, ownerAffiliations:OWNER,
                     orderBy:{field:CREATED_AT, direction:ASC}){
          pageInfo{ hasNextPage endCursor }
          nodes{ createdAt isFork
                 languages(first:8, orderBy:{field:SIZE, direction:DESC}){
                   edges{ size node{ name color } } } }
        }
      }
    }"""
    repos, after = [], None
    while True:
        data = gql(token, q, {"l": login, "after": after})["user"]["repositories"]
        repos += data["nodes"]
        if not data["pageInfo"]["hasNextPage"]:
            return repos
        after = data["pageInfo"]["endCursor"]


def demo_repos():
    rnd = random.Random(5)
    langs = [("Python", "#3572A5"), ("TypeScript", "#3178c6"), ("JavaScript", "#f1e05a"),
             ("HTML", "#e34c26"), ("CSS", "#563d7c"), ("Jupyter Notebook", "#DA5B0B")]
    out, d = [], datetime(2026, 7, 12, tzinfo=timezone.utc)
    for i in range(25):
        d += timedelta(days=rnd.randint(2, 9))
        edges = [{"size": rnd.randint(2000, 90000), "node": {"name": n, "color": c}}
                 for n, c in rnd.sample(langs, 3)]
        out.append({"createdAt": d.isoformat().replace("+00:00", "Z"), "isFork": False,
                    "languages": {"edges": edges}})
    return out


# --------------------------------------------------------------------------- #
# Chart helpers
# --------------------------------------------------------------------------- #
def card(title, body, css="", right=None):
    r = (f'<text x="315" y="34" text-anchor="end" font-size="12" fill="#8b949e">{escape(right)}</text>'
         if right else "")
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="340" height="200" viewBox="0 0 340 200" role="img" aria-label="{escape(title)}">
<style>text{{font-family:{SANS}}}{css}</style>
<rect x="1" y="1" rx="5" ry="5" width="338" height="198" fill="#0d1117" stroke="#2e343b"/>
<text x="25" y="34" font-size="17" font-weight="600" fill="#58a6ff">{escape(title)}</text>{r}
{body}
</svg>
"""


def grow_css(prefix, i, axis, origin, delay_pct):
    """Per-element keyframes so every loop re-staggers: grow, hold, shrink."""
    s = delay_pct * i
    return (f"@keyframes {prefix}{i}{{0%,{s}%{{transform:scale{axis}(0)}}"
            f"{s + 12}%,90%{{transform:scale{axis}(1)}}100%{{transform:scale{axis}(0)}}}}"
            f".{prefix}{i}{{transform-box:fill-box;transform-origin:{origin};"
            f"animation:{prefix}{i} 9s ease-in-out infinite}}")


FALLBACK = ["#3572A5", "#3178c6", "#f1e05a", "#e34c26", "#563d7c", "#89e051"]


def make_lang(repos):
    totals, colors = {}, {}
    for r in repos:
        if r.get("isFork"):
            continue
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            if n in EXCLUDE_LANGS:
                continue
            totals[n] = totals.get(n, 0) + e["size"]
            colors[n] = e["node"].get("color") or colors.get(n)
    if not totals:
        return None
    top = sorted(totals.items(), key=lambda kv: -kv[1])[:5]
    whole = sum(totals.values())
    biggest = top[0][1]
    css, body = "", []
    for i, (name, size) in enumerate(top):
        y = 56 + i * 25
        pct = size / whole * 100
        w = 158 * size / biggest
        col = colors.get(name) or FALLBACK[i % len(FALLBACK)]
        css += grow_css("lb", i, "X", "left center", 2)
        body.append(
            f'<text x="25" y="{y + 10}" font-size="12" fill="#c9d1d9">{escape(name)}</text>'
            f'<rect x="108" y="{y}" width="158" height="11" rx="5.5" fill="#161b22"/>'
            f'<rect class="lb{i}" x="108" y="{y}" width="{f(w)}" height="11" rx="5.5" fill="{col}"/>'
            f'<text x="316" y="{y + 10}" text-anchor="end" font-size="12" fill="#8b949e">{pct:.1f}%</text>'
        )
    body.append('<text x="25" y="189" font-size="9" fill="#6e7681">all repos \u00b7 notebooks excluded</text>')
    return card("Top Languages", "".join(body), css)


def smooth(points):
    """Catmull-Rom -> cubic Bezier path through points."""
    d = f"M{f(points[0][0])},{f(points[0][1])}"
    for i in range(len(points) - 1):
        p0 = points[max(i - 1, 0)]
        p1, p2 = points[i], points[i + 1]
        p3 = points[min(i + 2, len(points) - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d += f" C{f(c1[0])},{f(c1[1])} {f(c2[0])},{f(c2[1])} {f(p2[0])},{f(p2[1])}"
    return d


def make_repos(repos):
    own = [r for r in repos if not r.get("isFork")]
    if not own:
        return None
    dates = sorted(datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")) for r in own)
    first, last = dates[0], datetime.now(timezone.utc)
    months, y, m = [], first.year, first.month
    while (y, m) <= (last.year, last.month):
        months.append((y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    while len(months) < 5:                      # pad on the left so the line has room
        y0, m0 = months[0]
        months.insert(0, (y0, m0 - 1) if m0 > 1 else (y0 - 1, 12))
    months = months[-12:]
    cum = [sum(1 for d in dates if (d.year, d.month) <= ym) for ym in months]
    total = cum[-1]
    x0, x1, yb, yt = 34, 306, 148, 74
    peak = max(cum) or 1
    pts = [(x0 + (x1 - x0) * i / (len(cum) - 1), yb - (yb - yt) * v / peak) for i, v in enumerate(cum)]
    line = smooth(pts)
    area = f"{line} L{f(pts[-1][0])},{yb} L{f(pts[0][0])},{yb} Z"
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    step = 1 if len(months) <= 7 else 2
    labels = "".join(
        f'<text x="{f(pts[i][0])}" y="170" text-anchor="middle" font-size="11" fill="#8b949e">{names[months[i][1] - 1]}</text>'
        for i in range(0, len(months), step))
    dots = "".join(
        f'<circle cx="{f(x)}" cy="{f(yy)}" r="3" fill="#0d1117" stroke="{GREEN}" stroke-width="1.8"/>'
        for x, yy in pts[:-1]
    ) + f'<circle cx="{f(pts[-1][0])}" cy="{f(pts[-1][1])}" r="5" fill="{GREEN}"/>'
    css = (
        "@keyframes dl{0%{stroke-dashoffset:1;opacity:1}16%,88%{stroke-dashoffset:0;opacity:1}"
        "96%,100%{stroke-dashoffset:0;opacity:0}}"
        "@keyframes fa{0%,10%{opacity:0}24%,88%{opacity:1}96%,100%{opacity:0}}"
        ".ln{stroke-dasharray:1;animation:dl 9s ease-in-out infinite}"
        ".fa{animation:fa 9s ease-in-out infinite}"
    )
    body = (
        '<defs><linearGradient id="ar" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0" stop-color="#39d353" stop-opacity=".38"/><stop offset="1" stop-color="#39d353" stop-opacity="0"/>'
        '</linearGradient></defs>'
        f'<line x1="{x0}" y1="{yb}" x2="{x1}" y2="{yb}" stroke="#30363d"/>'
        f'<path class="fa" d="{area}" fill="url(#ar)"/>'
        f'<path class="ln" pathLength="1" d="{line}" fill="none" stroke="{GREEN}" stroke-width="2.6" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
        f'<g class="fa">{dots}</g>{labels}'
    )
    return card("Repos Built", body, css, right=f"{total} repos")


def make_rhythm(days):
    last = max(days)
    totals = [0] * 7
    for d, (c, _) in days.items():
        if (last - d).days < 84:
            totals[d.weekday()] += c
    peak = max(totals)
    if peak == 0:
        return None
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    full = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    best = totals.index(peak)

    def mix(t):  # dark green -> bright green
        a, b = (14, 68, 41), (57, 211, 83)
        return "#%02x%02x%02x" % tuple(int(a[k] + (b[k] - a[k]) * t) for k in range(3))

    css, body = "", []
    for i, v in enumerate(totals):
        h = max(4, 78 * v / peak)
        x = 38 + i * 40
        css += grow_css("rb", i, "Y", "center bottom", 2)
        body.append(
            f'<rect class="rb{i}" x="{x}" y="{f(148 - h)}" width="28" height="{f(h)}" rx="5" '
            f'fill="{mix(v / peak)}"/>'
            f'<text x="{x + 14}" y="168" text-anchor="middle" font-size="11" fill="#8b949e">{names[i]}</text>'
        )
    body.append(f'<line x1="30" y1="148" x2="316" y2="148" stroke="#30363d"/>')
    return card("Weekly Rhythm", "".join(body), css, right=f"Peak: {full[best]}")


# --------------------------------------------------------------------------- #
def write(name, content):
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, name), "w", encoding="utf-8") as fh:
        fh.write(content)
    print("wrote", os.path.join(OUT_DIR, name))


def main():
    login = os.environ.get("USERNAME") or os.environ.get("GITHUB_REPOSITORY_OWNER") or "octocat"

    # these two need no data, so they are always (re)written first
    write("header.svg", make_header())
    write("footer.svg", make_footer())

    if "--demo" in sys.argv:
        repos, days = demo_repos(), demo_days()
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            sys.exit("GITHUB_TOKEN is missing")
        repos, days = fetch_repos(token, login), fetch_days(token, login)

    failed = False
    for name, fn, arg in (("lang.svg", make_lang, repos), ("repos.svg", make_repos, repos),
                          ("rhythm.svg", make_rhythm, days)):
        try:
            svg = fn(arg)
            if svg:
                write(name, svg)
            else:
                print("no data for", name, "- keeping the old file")
        except Exception as exc:  # keep the other charts alive
            failed = True
            print("failed", name, exc)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
