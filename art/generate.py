import json
import math
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
from statistics import median

from PIL import Image, ImageDraw, ImageFont


ART = Path(__file__).resolve().parent
RAMP = [(251, 177, 60), (247, 129, 59), (238, 79, 91), (201, 53, 127), (155, 63, 176)]
MOTION = "@media (prefers-reduced-motion: reduce){*{animation:none!important}}"


def color(percentile):
    position = percentile * (len(RAMP) - 1)
    index = min(int(position), len(RAMP) - 2)
    fraction = position - index
    return "#" + "".join(f"{round(a + (b - a) * fraction):02x}"
                         for a, b in zip(RAMP[index], RAMP[index + 1]))


def circle(x, y, radius, attrs=""):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius:.1f}"{attrs}/>'


def group(fill, dots, attrs=""):
    return f'<g fill="{fill}"{attrs}>\n' + "\n".join(dots) + "\n</g>"


def write_svg(name, title, width, height, style, body):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" role="img">\n'
           f"<title>{title}</title>\n<style>\n{style}\n{MOTION}\n</style>\n"
           + "\n".join(body) + "\n</svg>\n")
    path = ART / f"{name}.svg"
    path.write_text(svg, encoding="utf-8")
    ET.parse(path)
    print(f"{path.name}: {path.stat().st_size:,} bytes")


def projected_zips(zips, width, height, cx, cy):
    phi1, phi2, phi0 = map(math.radians, (29.5, 45.5, 37.5))
    n = (math.sin(phi1) + math.sin(phi2)) / 2
    c = math.cos(phi1) ** 2 + 2 * n * math.sin(phi1)
    rho0 = 6371 * math.sqrt(c - 2 * n * math.sin(phi0)) / n

    def project(lat, lng):
        rho = 6371 * math.sqrt(c - 2 * n * math.sin(math.radians(lat))) / n
        theta = n * math.radians(lng + 96)
        return rho * math.sin(theta), rho0 - rho * math.cos(theta)

    points = [(*project(lat, lng), value) for lat, lng, value in zips
              if value is not None and 24 <= lat <= 50 and -125 <= lng <= -66]
    xmin, xmax = min(x for x, y, v in points), max(x for x, y, v in points)
    ymin, ymax = min(y for x, y, v in points), max(y for x, y, v in points)
    scale = min(width / (xmax - xmin), height / (ymax - ymin))

    def screen(x, y):
        return cx + (x - (xmin + xmax) / 2) * scale, cy - (y - (ymin + ymax) / 2) * scale

    return [(*screen(x, y), value) for x, y, value in points]


def neighbors(point):
    x, y = point
    return {(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)}


def name_cells():
    font = ImageFont.truetype("/System/Library/Fonts/Avenir Next.ttc", 500, index=0)
    name = "WEI JASPER CHEN"
    cap_height = -font.getbbox("H", anchor="ls")[1]
    rows = 13
    masks = {}
    for letter in set(name) - {" "}:
        left, _, right, _ = font.getbbox(letter, anchor="ls")
        mask = Image.new("L", (right - left, cap_height))
        ImageDraw.Draw(mask).text((-left, cap_height), letter, font=font, fill=255, anchor="ls")
        xmin, _, xmax, _ = mask.getbbox()
        masks[letter] = mask.crop((xmin, 0, xmax, cap_height))

    grids = {letter: mask.resize((round(mask.width * rows / cap_height), rows), Image.Resampling.BOX)
             for letter, mask in masks.items()}

    cells = set()
    offset = 0
    for letter in name:
        if letter == " ":
            offset += 4
            continue
        grid = grids[letter]
        # This coverage threshold produces a lively seed with three-cell stems.
        glyph = {(x, y) for y in range(rows) for x in range(grid.width)
                 if grid.getpixel((x, y)) >= 108}
        while True:
            cleaned = {point for point in glyph if len(neighbors(point) & glyph) >= 2}
            if cleaned == glyph:
                break
            glyph = cleaned
        cells.update((offset + x, y) for x, y in glyph)
        offset += grid.width + 2

    left, right = min(x for x, y in cells), max(x for x, y in cells)
    return {(x + round((175 - left - right) / 2), y + (52 - rows) // 2) for x, y in cells}


def life_frames():
    frames = [name_cells()]
    offsets = [(x, y) for x in (-1, 0, 1) for y in (-1, 0, 1) if x or y]
    for _ in range(48):
        cells = frames[-1]
        counts = Counter((x + dx, y + dy) for x, y in cells for dx, dy in offsets)
        frames.append({cell for cell, count in counts.items() if count == 3 or (count == 2 and cell in cells)})
    return frames


def life_path(cells):
    rows = defaultdict(list)
    for x, y in sorted(cells):
        if 0 <= x < 176 and 0 <= y < 52:
            rows[y].append(x)
    parts = []
    for y, xs in sorted(rows.items()):
        for _, run in groupby(enumerate(xs), key=lambda item: item[1] - item[0]):
            dots = [x for _, x in run]
            length = dots[-1] - dots[0]
            parts.append(f"M{dots[0]} {y}h{length or ''}.03")
    return "".join(parts)


def life_timing():
    events = [(0, 0)]
    time = 4.5
    for generation in range(1, 49):
        events.append((generation, time))
        if generation < 48:
            time += .1 + .15 * ((48 - generation) / 47) ** 4
    time += .3
    for generation in range(47, -1, -1):
        events.append((generation, time))
        if generation:
            time += .033 + .045 * ((47 - generation) / 46) ** 4
    duration = time + .24

    keys = [{0: 0, duration: 0} for _ in range(49)]
    keys[0] = {0: 1, duration: 1, events[1][1]: 1, events[2][1]: .45, events[3][1]: 0}
    for i, (generation, start) in enumerate(events[1:], 1):
        opacity = keys[generation]
        opacity.update({start - .001: 0, start: 1})
        if i == len(events) - 1:
            continue
        next_time = events[i + 1][1]
        fade_end = events[i + 2][1] if i + 2 < len(events) else duration
        if generation == 48:
            opacity.update({next_time: 1, fade_end: .45, events[i + 3][1]: 0})
        else:
            if i + 2 < len(events) and events[i + 2][0] == generation:
                fade_end -= .001
            opacity.update({next_time: 1, fade_end: 0})

    style = [f"path{{animation-duration:{duration:.5f}s;animation-timing-function:linear;animation-iteration-count:infinite}}"]
    for i, opacity in enumerate(keys):
        stops = "".join(f"{time / duration * 100:.5f}%{{opacity:{value:g}}}" for time, value in sorted(opacity.items()))
        style.append(f"@keyframes life{i}{{{stops}}}")
    return "\n".join(style)


def banner():
    frames = life_frames()
    stops = [f'<stop offset="{i / (len(RAMP) - 1):g}" stop-color="{color(i / (len(RAMP) - 1))}"/>'
             for i in range(len(RAMP))]
    body = ['<defs><linearGradient id="life" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="175" y2="0">'
            + "".join(stops) + "</linearGradient></defs>",
            '<g transform="translate(2.5 2.5) scale(5)" fill="none" stroke="url(#life)" '
            'stroke-width=".88" stroke-linecap="round" stroke-dasharray=".02 .98">']
    for i, cells in enumerate(frames):
        body.append(f'<path opacity="{int(i == 0)}" style="animation-name:life{i}" d="{life_path(cells)}"/>')
    body.append("</g>")
    write_svg("banner", "Wei Jasper Chen", 880, 260, life_timing(), body)
    print("Live cells per generation:", " ".join(str(len(cells)) for cells in frames))


def grid_dot(x, y, attrs="", radius=3.2):
    return circle(5 + 10 * x, 5 + 10 * y, radius, attrs)


def tile(name, title, style, body):
    background = group("#8b949e", [grid_dot(x, y) for y in range(13) for x in range(25)], ' opacity=".22"')
    write_svg(name, title, 250, 130, style, [background, *body])


def domapus(zips):
    points = projected_zips(zips, 20.5, 12.4, 12, 6)
    cells = defaultdict(list)
    coverage = defaultdict(set)
    for x, y, value in points:
        col, row = round(x), round(y)
        cells[col, row].append(value)
        coverage[col, row].add((math.floor((x - col + .5) * 5), math.floor((y - row + .5) * 5)))

    # ZIPs in at least three separate subcells preserve narrow coastal features.
    region = {cell: median(values) for cell, values in cells.items() if len(coverage[cell]) >= 3}
    empty = {(x, y) for x in range(25) for y in range(13)} - region.keys()
    outside = {cell for cell in empty if cell[0] in (0, 24) or cell[1] in (0, 12)}
    stack = list(outside)
    while stack:
        nearby = neighbors(stack.pop()) & (empty - outside)
        outside.update(nearby)
        stack.extend(nearby)
    holes = empty - outside
    while holes:
        filled = {cell: median(cells.get(cell) or [region[p] for p in neighbors(cell) & region.keys()])
                  for cell in holes if neighbors(cell) & region.keys()}
        region.update(filled)
        holes -= filled.keys()

    dots = []
    for i, ((x, y), _) in enumerate(sorted(region.items(), key=lambda item: (item[1], item[0]))):
        fill = color(i / (len(region) - 1))
        dots.append(grid_dot(x, y, f' fill="{fill}" class="heat" style="--d:{-(x * .18 + y * .11):.1f}s"'))
    style = """
.heat{animation:shimmer 6s ease-in-out var(--d) infinite}
@keyframes shimmer{0%,100%{opacity:1}50%{opacity:.7}}
"""
    tile("domapus", "Domapus", style, dots)


def acupath():
    walls = {(x, y) for x in range(2, 23) for y in (1, 11)}
    walls |= {(x, y) for x in (2, 22) for y in range(1, 12) if (x, y) != (2, 9)}
    walls |= {(9, y) for y in range(2, 11) if y != 7}
    walls |= {(16, y) for y in range(2, 11) if y != 4}
    walls |= {(x, 4) for x in range(3, 9) if x != 6}
    walls |= {(x, 8) for x in range(10, 16) if x != 13}
    walls |= {(x, 8) for x in range(17, 22) if x != 19}
    waypoints = [(1, 9), (5, 9), (5, 7), (12, 7), (12, 4), (20, 4), (20, 6)]
    route = [waypoints[0]]
    for (x, y), (ex, ey) in zip(waypoints, waypoints[1:]):
        length = abs(ex - x) + abs(ey - y)
        route.extend((x + i * (ex - x) // length, y + i * (ey - y) // length)
                     for i in range(1, length + 1))
    assert not walls.intersection(route)

    body = [group("#8b949e", [grid_dot(x, y) for x, y in sorted(walls)])]
    style = []
    walk = ["0%{opacity:0}"]
    for i, (x, y) in enumerate(route):
        start = 5 + 2.1 * i
        fill = color(i / (len(route) - 1))
        body.append(grid_dot(x, y, f' fill="{fill}" style="animation:step{i} 12s linear infinite"'))
        style.append(f"@keyframes step{i}{{0%,{start:.1f}%{{opacity:0}}"
                     f"{start + 1:.1f}%,77%{{opacity:1}}94%,100%{{opacity:0}}}}")
        x0, y0 = route[0]
        walk.append(f"{start:.1f}%{{opacity:1;transform:translate({10 * (x - x0)}px,{10 * (y - y0)}px)}}")
    walk.append("63%,100%{opacity:0}")
    style.append(".walker{animation:walk 12s steps(1,end) infinite}")
    style.append("@keyframes walk{" + "".join(walk) + "}")
    style.append("""
.arrival{animation:arrival 12s ease-out infinite}
@keyframes arrival{
  0%,59.6%{opacity:0;r:3.2px}
  61%{opacity:.8;r:3.2px}
  74%,100%{opacity:0;r:10px}
}
""")
    body.append(grid_dot(*route[0], ' class="walker" fill="#fbb13c" stroke="#f7813b" stroke-width=".8" opacity="0"', 4.2))
    body.append(grid_dot(*route[-1], ' class="arrival" fill="none" stroke="#9b3fb0" stroke-width="1" opacity="0"'))
    tile("acupath", "AcuPath", "\n".join(style), body)


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as file:
        zips = json.load(file)
    banner()
    domapus(zips)
    acupath()
