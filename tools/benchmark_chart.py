"""Draw docs/img/benchmark.svg from the "All" rows of EVALUATION.md."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
NAMES = {"plant": "Generated site", "fan (holdout)": "Fan recordings", "pump (holdout)": "Pump recordings"}


def main():
    rows = []
    for part in re.split(r"^## ", (ROOT / "EVALUATION.md").read_text(encoding="utf-8"), flags=re.M)[1:]:
        name = part.splitlines()[0].strip()
        if name not in NAMES:
            continue
        cells = re.search(r"^\| \*\*All\*\* \|(.+)$", part, re.M)[1].split("|")
        runs, _, true, false, missed, normal, unsure, wrong = [int(c) for c in cells[:8]]
        counts = (true + normal, unsure, false + missed + wrong)
        if sum(counts) != runs:
            raise ValueError(f"{name}: outcomes do not add up to {runs} runs")
        rows.append((name, runs, counts))
    style = [("Correct", "#146954", "#fff"), ("No decision", "#b4bab4", "#1a201f"), ("Wrong", "#eb4c16", "#1a201f")]
    out, x = [], 30
    for label, fill, _ in style:
        out.append(f'<rect x="{x}" y="84" width="14" height="14" rx="3" fill="{fill}"/><text x="{x+21}" y="96">{label}</text>')
        x += 50 + 8 * len(label)
    y, group = 122, None
    for name, runs, counts in rows:
        real = "holdout" in name
        if real != group:
            y += 16 if group is None else 30
            out.append(f'<text x="30" y="{y}" font-size="13" fill="#525957">{"Real recordings, held out" if real else "Simulated by us"}</text>')
            y, group = y + 14, real
        out.append(f'<text x="30" y="{y+18}" font-weight="600">{NAMES[name]}</text><text x="178" y="{y+18}" font-size="13" fill="#525957">{runs} runs</text>')
        x = 250
        for count, (_, fill, ink) in zip(counts, style):
            if count:
                w = 600 * count / runs
                out.append(f'<rect x="{x:.1f}" y="{y}" width="{w-2:.1f}" height="26" rx="4" fill="{fill}"/>'
                           f'<text x="{x+w/2-1:.1f}" y="{y+18}" text-anchor="middle" font-weight="600" fill="{ink}">{count}</text>')
                x += w
        y += 38
    words = ". ".join(f"{NAMES[n]}: {c[0]} correct, {c[1]} no decision, {c[2]} wrong of {r}" for n, r, c in rows)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 {y+10}" role="img" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="15" fill="#1a201f">'
           f'<title>Benchmark outcomes</title><desc>{words}</desc><rect x=".5" y=".5" width="879" height="{y+9}" rx="8" fill="#f8f8f5" stroke="#cfd1cb"/>'
           '<text x="30" y="40" font-size="22" font-weight="600">Reliable on our simulator, weak on real fans</text>'
           '<text x="30" y="63" font-size="14" fill="#525957">Share of runs by outcome. Counts are printed in the bars.</text>' + "".join(out) + "</svg>\n")
    (ROOT / "docs/img").mkdir(parents=True, exist_ok=True)
    (ROOT / "docs/img/benchmark.svg").write_text(svg, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
