#!/usr/bin/env python3
"""Seal the claims in README.md into a SHA-256 Merkle tree.

Each bullet between <!-- CLAIMS:START --> and <!-- CLAIMS:END --> is a leaf:
    leaf   = sha256("leaf:" + normalized claim text)
    padding= sha256("pad:" + index)           (up to the next power of two)
    parent = sha256(left_hex + right_hex)
The root is written into the README seal note and into the animated header SVGs.

    python3 scripts/seal.py           # recompute, update README + assets if the root changed
    python3 scripts/seal.py --verify  # check the README still matches its recorded root
"""
import datetime
import hashlib
import math
import pathlib
import re
import sys

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
README = ROOT_DIR / "README.md"
ASSETS = ROOT_DIR / "assets"

h = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()


def claims(text):
    block = re.search(r"<!-- CLAIMS:START -->(.*?)<!-- CLAIMS:END -->", text, re.S)
    if not block:
        sys.exit("No CLAIMS block found in README.md")
    out = []
    for line in block.group(1).splitlines():
        if not line.strip().startswith("- "):
            continue
        tag = re.search(r"<!--\s*(.*?)\s*-->", line)
        body = re.sub(r"<!--.*?-->", "", line).strip()[2:]
        body = re.sub(r"[*_`]", "", body)
        out.append((tag.group(1) if tag else body[:10], re.sub(r"\s+", " ", body).strip()))
    return out


def tree(items):
    n = 2 ** max(1, math.ceil(math.log2(max(2, len(items)))))
    level = [h("leaf:" + t) for _, t in items]
    level += [h(f"pad:{i}") for i in range(len(level), n)]
    levels = [level]
    while len(level) > 1:
        level = [h(level[i] + level[i + 1]) for i in range(0, len(level), 2)]
        levels.append(level)
    return levels


def fade(delay, dur=0.5):
    """Opacity 0 -> 1 after `delay`s. Without SMIL support the element simply stays visible."""
    total = delay + dur
    return f'<animate attributeName="opacity" values="0;0;1" keyTimes="0;{delay / total:.3f};1" dur="{total:.2f}s" fill="freeze"/>'


def draw(delay, dur=1.1):
    total = delay + dur
    return (f'<animate attributeName="stroke-dashoffset" values="420;420;0" keyTimes="0;{delay / total:.3f};1" '
            f'calcMode="spline" keySplines="0 0 1 1;.5 0 .2 1" dur="{total:.2f}s" fill="freeze"/>')


def header_svg(items, levels, root, date, dark):
    W, H = 1200, 400
    bg, ink, muted = ("#0a0f2c", "#eef0fb", "#a9b0cc") if dark else ("#ffffff", "#141a33", "#545b73")
    edge, pulse, leaf = ("#9fb4ff", "#c9d4ff", "#ffffff") if dark else ("#1b2a8c", "#1b2a8c", "#1b2a8c")
    x0, x1, ytop, ybot = 640, 1150, 78, 330
    L = len(levels)
    pos = []
    for d, lv in enumerate(levels):
        y = ybot - (ybot - ytop) * d / (L - 1)
        pos.append([(x0 + (x1 - x0) * (i + 0.5) / len(lv), y) for i in range(len(lv))])

    def curve(a, b):
        my = (a[1] + b[1]) / 2
        return f"M{a[0]:.1f},{a[1]:.1f} C{a[0]:.1f},{my:.1f} {b[0]:.1f},{my:.1f} {b[0]:.1f},{b[1]:.1f}"

    edges, paths = [], []
    for d in range(1, L):
        for i, p in enumerate(pos[d]):
            for j in (2 * i, 2 * i + 1):
                delay = 0.25 + (d - 1) * 0.35 + j * 0.03
                edges.append(f'<path class="e" stroke-dasharray="420" d="{curve(pos[d-1][j], p)}">{draw(delay)}</path>')
    for i in range(len(items)):
        segs, j = [], i
        for d in range(1, L):
            a, b = pos[d - 1][j], pos[d][j // 2]
            seg = curve(a, b)
            segs.append(seg if d == 1 else seg.replace("M", "L", 1))
            j //= 2
        paths.append(f'<path id="p{i}" d="{" ".join(segs)}" fill="none" stroke="none"/>')
    pulses = "".join(
        f'<circle r="4" fill="{pulse}" filter="url(#glow)" opacity="0"><animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.1;.85;1" dur="2.6s" begin="{2.2 + i * 0.9:.1f}s" repeatCount="indefinite"/>'
        f'<animateMotion dur="2.6s" begin="{2.2 + i * 0.9:.1f}s" repeatCount="indefinite" calcMode="spline" keyTimes="0;1" keySplines=".5 0 .3 1"><mpath href="#p{i}"/></animateMotion></circle>'
        for i in range(len(items))
    )
    nodes = []
    for d in range(1, L - 1):
        for x, y in pos[d]:
            nodes.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{edge}">{fade(0.5 + d * 0.35)}</circle>')
    for i, (x, y) in enumerate(pos[0]):
        real = i < len(items)
        nodes.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{7 if real else 4}" '
            + (f'fill="{leaf}">' if real else f'fill="none" stroke="{edge}" stroke-opacity=".5">') + fade(0.1 + i * 0.06) + '</circle>'
        )
        if real:
            nodes.append(f'<text class="lbl" x="{x:.1f}" y="{y + 30:.1f}" text-anchor="middle">{items[i][0]}{fade(0.1 + i * 0.06)}</text>')
    rx, ry = pos[-1][0]
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Ashutosh Gairola, backend and applied AI engineer. README sealed with Merkle root {root[:12]}">
<style>
.t{{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}}
.m{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}}
.e{{fill:none;stroke:{edge};stroke-opacity:.45;stroke-width:1.6}}
.lbl{{font:500 12px -apple-system,"Segoe UI",Helvetica,Arial,sans-serif;fill:{muted}}}
</style>
<defs>
<linearGradient id="foil" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#7af5d6"/><stop offset=".35" stop-color="#9fb4ff"/><stop offset=".65" stop-color="#f0a6ff"/><stop offset="1" stop-color="#ffd59e"/>
<animateTransform attributeName="gradientTransform" type="rotate" from="0 .5 .5" to="360 .5 .5" dur="9s" repeatCount="indefinite"/>
</linearGradient>
<pattern id="grid" width="32" height="32" patternUnits="userSpaceOnUse"><path d="M32 0H0V32" fill="none" stroke="{ink}" stroke-opacity=".05"/></pattern>
<filter id="glow" x="-200%" y="-200%" width="500%" height="500%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
</defs>
<rect width="{W}" height="{H}" rx="16" fill="{bg}"/>
<rect width="{W}" height="{H}" rx="16" fill="url(#grid)"/>
<g class="t">{fade(0, .8)}
<text x="56" y="92" font-size="15" font-weight="600" fill="{edge}">Backend &amp; Applied AI Engineer · Gurugram, India</text>
<text x="54" y="160" font-size="62" font-weight="800" letter-spacing="-2" fill="{ink}">Ashutosh Gairola</text>
<text x="56" y="208" font-size="21" fill="{muted}">I build systems that make slow things fast</text>
<text x="56" y="236" font-size="21" fill="{muted}">and sensitive things provable.</text>
</g>
<g>{fade(1.9, .6)}
<text class="t" x="56" y="300" font-size="13" font-weight="600" fill="{muted}">This README is sealed. Merkle root of {len(items)} claims, {date}:</text>
<text class="m" x="56" y="326" font-size="14" fill="{ink}" id="root">{root[:32]}</text>
<text class="m" x="56" y="346" font-size="14" fill="{ink}">{root[32:]}</text>
</g>
{"".join(paths)}
{"".join(edges)}
{"".join(nodes)}
{pulses}
<g transform="translate({rx:.1f},{ry:.1f})"><g>{fade(1.7, .35)}
<animateTransform attributeName="transform" type="scale" values="1.8;1.8;1" keyTimes="0;{1.7/2.3:.3f};1" calcMode="spline" keySplines="0 0 1 1;.2 .9 .3 1.3" dur="2.3s" fill="freeze"/>
<circle r="30" fill="none" stroke="url(#foil)" stroke-width="2" opacity=".6"><animate attributeName="r" values="30;52" dur="2.4s" begin="2.3s" repeatCount="indefinite"/><animate attributeName="opacity" values=".6;0" dur="2.4s" begin="2.3s" repeatCount="indefinite"/></circle>
<circle r="28" fill="url(#foil)"/>
<circle r="22" fill="none" stroke="#ffffff" stroke-opacity=".7" stroke-dasharray="2 3"/>
<path d="M-9,0 l6,6 l12,-13" fill="none" stroke="#0a0f2c" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
<text class="m" y="-40" text-anchor="middle" font-size="12" fill="{muted}">root {root[:8]}</text>
</g></g>
</svg>
'''


def note(n, root):
    return (
        "<!-- SEAL:START -->\n"
        "> [!NOTE]\n"
        f"> **This README is sealed.** The {n} claims above are leaves of a SHA-256 Merkle tree with root\n"
        f"> `{root}`.\n"
        "> Change one word and the root changes. Check it yourself: clone this repo and run `python3 scripts/seal.py --verify`.\n"
        "<!-- SEAL:END -->"
    )


def main():
    text = README.read_text()
    items = claims(text)
    levels = tree(items)
    root = levels[-1][0]
    recorded = re.search(r"<!-- SEAL:START -->.*?`([0-9a-f]{64})`.*?<!-- SEAL:END -->", text, re.S)
    recorded = recorded.group(1) if recorded else None

    if "--verify" in sys.argv:
        for (tag, t), leaf in zip(items, levels[0]):
            print(f"  {leaf[:12]}  {tag}")
        print(f"computed root  {root}\nrecorded root  {recorded}")
        if root == recorded:
            print("OK: every claim matches the sealed root.")
            return
        sys.exit("BROKEN: the claims no longer match the recorded root.")

    if root == recorded and (ASSETS / "header-dark.svg").exists():
        print("Seal unchanged:", root)
        return
    date = datetime.date.today().strftime("%d %b %Y")
    ASSETS.mkdir(exist_ok=True)
    (ASSETS / "header-dark.svg").write_text(header_svg(items, levels, root, date, True))
    (ASSETS / "header-light.svg").write_text(header_svg(items, levels, root, date, False))
    text = re.sub(r"<!-- SEAL:START -->.*?<!-- SEAL:END -->", lambda _: note(len(items), root), text, flags=re.S)
    README.write_text(text)
    print("Sealed:", root)


if __name__ == "__main__":
    main()
