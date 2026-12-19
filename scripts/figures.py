"""Produce repeatable multi-panel figures and optional offline HTML charts."""

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
import pandas as pd

from research import ROOT, fingerprint, load, save


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("data", type=Path)
    cli.add_argument("--panel", required=True, action="append", help="kind,x[,y] (line,bar,scatter,hist)")
    cli.add_argument("--template", type=Path, default=ROOT / "figure.example.json")
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--title", default="Research figure")
    cli.add_argument("--interactive", action="store_true")
    args = cli.parse_args()
    style = load(args.template)
    frame = pd.read_csv(args.data)
    if frame.empty or not 1 <= len(args.panel) <= 6:
        cli.error("Use nonempty input and one to six panels.")
    panels = []
    for panel in args.panel:
        kind, *fields = panel.split(",")
        if kind not in {"bar", "line", "scatter", "hist"} or len(fields) != (1 if kind == "hist" else 2) or any(
            name not in frame.columns for name in fields
        ):
            cli.error(f"Invalid panel: {panel}")
        panels.append((kind, fields))
    args.out.mkdir(parents=True, exist_ok=False)
    with plt.rc_context({"font.family": style["font_family"], "font.size": style["font_size"]}):
        figure, axes = plt.subplots(1, len(panels), figsize=(style["width"], style["height"]),
                                    squeeze=False, layout="constrained")
        figure.suptitle(args.title)
        interactive = []
        for index, (axis, (kind, fields)) in enumerate(zip(axes[0], panels)):
            color = style["colors"][index % len(style["colors"])]
            x, *ys = [frame[name] for name in fields]
            method = {"line": "plot"}.get(kind, kind)
            getattr(axis, method)(x, *ys, color=color)
            axis.set(xlabel=fields[0], ylabel=fields[1] if ys else "Count")
            axis.grid(style["grid"], alpha=0.25)
            if args.interactive:
                import plotly.express as px
                factory = getattr(px, "histogram" if kind == "hist" else kind)
                chart = factory(frame, x=fields[0], **({"y": fields[1]} if ys else {}),
                                color_discrete_sequence=[color])
                interactive.append(chart.to_html(full_html=False, include_plotlyjs=(not interactive)))
        for extension in ("png", "svg", "pdf"):
            figure.savefig(args.out / f"figure.{extension}", dpi=style["dpi"])
        plt.close(figure)
    if interactive:
        (args.out / "figure.html").write_text("<!doctype html><html lang='en'><meta charset='utf-8'>"
                                               "<title>Research figure</title>" + "".join(interactive) + "</html>", encoding="utf-8")
    save(args.out / "figure.json", {"data_sha256": fingerprint(args.data), "template_sha256": fingerprint(args.template),
                                    "panels": panels, "title": args.title, "interactive": args.interactive})


if __name__ == "__main__":
    main()
