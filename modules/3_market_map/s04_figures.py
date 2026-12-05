"""Step 4: figures for the report (reports/figures/market_*.png; report figures also go to web/report/img/)."""
from __future__ import annotations

import collections

import numpy as np
import pandas as pd
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from matplotlib.patches import PathPatch, Patch, Rectangle
from matplotlib.path import Path

import mm_common as C
from s02_regions import fill_by_neighbours

plt = C.use_style()

CORE = (-118.70, -118.02, 33.72, 34.31)        # lon_min, lon_max, lat_min, lat_max: where most listings are
ASPECT = 1 / np.cos(np.radians(34.0))
NO_DATA, NO_DATA_HATCH = "#ECE9E2", "#C9C4B8"
REGION_LABELS = {   # region -> label position (lon, lat), placed by hand inside each region
    "Coast": (-118.555, 33.955), "Central LA & Westside": (-118.405, 34.035), "Northeast LA": (-118.215, 34.13),
    "Downtown": (-118.245, 34.052), "Koreatown & South LA": (-118.29, 33.985), "Luxury hills": (-118.455, 34.105),
    "Valleys & foothills": (-118.47, 34.205), "Outer suburbs": (-118.10, 33.93),
}
LANDMARKS = {   # area -> label (and a small offset in degrees when the centre is crowded)
    "Santa Monica": ("Santa Monica", (-0.01, 0)), "Venice": ("Venice", (0, -0.008)),
    "Beverly Hills": ("Beverly Hills", (0.014, -0.003)), "West Hollywood": ("West Hollywood", (-0.03, 0.012)),
    "Hollywood": ("Hollywood", (0.012, 0.014)), "Downtown": ("Downtown", (0, 0)),
    "Koreatown": ("Koreatown", (0, -0.002)), "Exposition Park": ("USC", (0, 0)),
    "Westwood": ("UCLA", (-0.012, -0.004)), "Pasadena": ("Pasadena", (0, 0)), "Glendale": ("Glendale", (0, 0)),
    "Burbank": ("Burbank", (0, 0)), "Long Beach": ("Long Beach", (0.01, 0.01)), "Sherman Oaks": ("Sherman Oaks", (0, 0)),
    "Inglewood": ("Inglewood", (0, 0)), "Silver Lake": ("Silver Lake", (0.008, 0)), "Torrance": ("Torrance", (0, 0)),
    "Manhattan Beach": ("Manhattan Beach", (-0.012, 0)), "Culver City": ("Culver City", (0, -0.004)),
}


def tint(hex_color: str, amount: float = 0.55) -> tuple:
    """Mix a colour with white (amount = share of white)."""
    rgb = np.array([int(hex_color[i:i + 2], 16) for i in (1, 3, 5)]) / 255
    return tuple(rgb + (1 - rgb) * amount)


def feature_path(geom: dict) -> Path:
    verts, codes = [], []
    for poly in geom["coordinates"]:
        for ring in poly:
            r = np.asarray(ring)[:, :2]
            verts.extend(r); codes.extend([Path.MOVETO] + [Path.LINETO] * (len(r) - 2) + [Path.CLOSEPOLY])
    return Path(np.asarray(verts), codes)


def shared_edges(geo: dict, label: dict[str, object]) -> list[np.ndarray]:
    """Polygon edges shared by two areas whose labels differ (e.g. City of LA vs. not)."""
    owners = collections.defaultdict(set)
    for f in geo["features"]:
        nm = f["properties"]["neighbourhood"]
        for poly in f["geometry"]["coordinates"]:
            for ring in poly:
                r = [(round(x, 6), round(y, 6)) for x, y in np.asarray(ring)[:, :2]]
                for a, b in zip(r[:-1], r[1:]):
                    owners[(a, b) if a < b else (b, a)].add(nm)
    return [np.array(e) for e, o in owners.items() if len({label.get(nm) for nm in o}) == 2]


def area_size(geom: dict) -> float:
    r = np.asarray(geom["coordinates"][0][0])
    x, y = r[:, 0], r[:, 1]
    return 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))


def draw_areas(ax, geo, areas: pd.DataFrame, colors=C.TYPE_COLOR, lw=0.35, fade=0.0):
    """Fill each area by market type. Lighter = low confidence; hatched grey = not enough data."""
    feats = sorted(geo["features"], key=lambda f: -area_size(f["geometry"]))   # big first, so enclaves sit on top
    for f in feats:
        nm = f["properties"]["neighbourhood"]
        row = areas.loc[nm] if nm in areas.index else None
        if row is None or pd.isna(row["market_type"]):
            kw = dict(facecolor=NO_DATA, hatch="////", edgecolor=NO_DATA_HATCH)
        else:
            c = colors[row["market_type"]]
            kw = dict(facecolor=tint(c, 0.55) if row["confidence"] == "low" else c, edgecolor="none")
            if fade:
                kw["facecolor"] = tint(c, fade) if row["confidence"] == "high" else tint(c, min(0.85, fade + 0.3))
        ax.add_patch(PathPatch(feature_path(f["geometry"]), lw=0, **kw))
    # 2px-style surface gap between areas
    segs = [np.asarray(r)[:, :2] for f in geo["features"] for poly in f["geometry"]["coordinates"] for r in poly]
    ax.add_collection(LineCollection(segs, colors="white", linewidths=lw, zorder=3))


def frame(ax, box=CORE):
    ax.set_xlim(box[0], box[1]); ax.set_ylim(box[2], box[3]); ax.set_aspect(ASPECT)
    ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)


def label(ax, x, y, text, size=8.5, weight="normal"):
    import matplotlib.patheffects as pe
    ax.text(x, y, text, ha="center", va="center", fontsize=size, color=C.INK, weight=weight, zorder=6,
            path_effects=[pe.withStroke(linewidth=2.6, foreground="white")])


def centre(geom: dict) -> np.ndarray:
    rings = [np.asarray(p[0])[:, :2] for p in geom["coordinates"]]
    r = max(rings, key=len)
    return r.mean(0)


def types_map(areas: pd.DataFrame, geo: dict) -> None:
    fig = plt.figure(figsize=(10, 7.4))
    ax = fig.add_axes([0.0, 0.0, 0.72, 0.92])
    draw_areas(ax, geo, areas)
    grp = {f["properties"]["neighbourhood"]: f["properties"]["neighbourhood_group"] == C.CITY for f in geo["features"]}
    ax.add_collection(LineCollection(shared_edges(geo, grp), colors=C.INK, linewidths=1.1, zorder=4))
    cen = {f["properties"]["neighbourhood"]: centre(f["geometry"]) for f in geo["features"]}
    for nm, (text, (dx, dy)) in LANDMARKS.items():
        x, y = cen[nm]
        if CORE[0] < x < CORE[1] and CORE[2] < y < CORE[3]:
            label(ax, x + dx, y + dy, text)
    frame(ax)
    fig.text(0.0, 0.975, "Five market types across LA neighbourhoods", fontsize=13, weight="bold", color=C.INK, va="top")
    fig.text(0.0, 0.94, "Sep 2026 snapshot · K-means on 184 areas with 30+ listings · black line = City of LA boundary",
             fontsize=9.5, color=C.INK_SOFT, va="top")

    # legend + county inset in the right column
    lg = fig.add_axes([0.74, 0.40, 0.26, 0.50]); lg.axis("off")
    typed = areas[areas["confidence"] == "high"]
    handles = [Patch(facecolor=C.TYPE_COLOR[t], edgecolor="none",
                     label=f"{t}\n{(typed.market_type == t).sum()} areas · {int(typed.n_listings[typed.market_type == t].sum()):,} listings")
               for t in C.TYPES]
    handles += [Patch(facecolor=tint(C.TYPE_COLOR["Mostly-monthly homes"], 0.55), edgecolor="none",
                      label="Lighter: 10–29 listings,\nnearest type (low confidence)"),
                Patch(facecolor=NO_DATA, hatch="////", edgecolor=NO_DATA_HATCH, label="Fewer than 10 listings:\nnot enough data"),
                Line2D([], [], color=C.INK, lw=1.4, label="City of LA boundary")]
    lg.legend(handles=handles, loc="upper left", fontsize=8.6, handlelength=1.4, handleheight=1.2, labelspacing=0.9,
              borderaxespad=0)
    ins = fig.add_axes([0.75, 0.02, 0.24, 0.34])
    draw_areas(ins, geo, areas, lw=0.15)
    ins.add_patch(Rectangle((CORE[0], CORE[2]), CORE[1] - CORE[0], CORE[3] - CORE[2], fill=False, ec=C.INK, lw=1.0, zorder=5))
    frame(ins, (-118.95, -117.64, 33.30, 34.83))
    ins.set_title("All of LA County (box = main map)", fontsize=8.5, color=C.INK_SOFT, loc="left")
    C.save(fig, "market_types_map.png", web=True)
    plt.close(fig)


def regions_map(areas: pd.DataFrame, geo: dict) -> None:
    fig = plt.figure(figsize=(10, 7.4))
    ax = fig.add_axes([0.0, 0.0, 0.72, 0.92])
    draw_areas(ax, geo, areas, fade=0.45)
    names = [f["properties"]["neighbourhood"] for f in geo["features"]]
    reg = fill_by_neighbours(areas["region"].reindex(names), C.adjacency(geo)).to_dict()
    ax.add_collection(LineCollection(shared_edges(geo, reg), colors=C.INK, linewidths=1.8, zorder=4))
    assert set(REGION_LABELS) == set(areas["region"].dropna()), "REGION_LABELS must match the region names in s02"
    for r, (x, y) in REGION_LABELS.items():
        label(ax, x, y, r, size=9.5, weight="bold")
    frame(ax)
    sel = pd.read_csv(C.OUT / "regions_selection.csv").query("regions == 8").set_index("method")
    fig.text(0.0, 0.975, "Eight connected regions (thick lines) over the market types", fontsize=13, weight="bold", va="top")
    fig.text(0.0, 0.94, f"Ward clustering, only touching areas may merge · explains {sel.loc['ward', 'r2']:.0%} of feature variance "
             f"(spectral: {sel.loc['spectral', 'r2']:.0%})", fontsize=9.5, color=C.INK_SOFT, va="top")
    lg = fig.add_axes([0.74, 0.40, 0.26, 0.50]); lg.axis("off")
    lg.legend(handles=[Patch(facecolor=tint(C.TYPE_COLOR[t], 0.45), label=t) for t in C.TYPES]
              + [Line2D([], [], color=C.INK, lw=1.8, label="Region boundary")], loc="upper left", fontsize=9, borderaxespad=0)
    ins = fig.add_axes([0.75, 0.02, 0.24, 0.34])
    draw_areas(ins, geo, areas, lw=0.15, fade=0.45)
    ins.add_collection(LineCollection(shared_edges(geo, reg), colors=C.INK, linewidths=0.9, zorder=4))
    ins.add_patch(Rectangle((CORE[0], CORE[2]), CORE[1] - CORE[0], CORE[3] - CORE[2], fill=False, ec=C.INK, lw=0.8, ls="-", zorder=5))
    frame(ins, (-118.95, -117.64, 33.30, 34.83))
    ins.set_title("All of LA County", fontsize=8.5, color=C.INK_SOFT, loc="left")
    C.save(fig, "market_regions_map.png")
    plt.close(fig)


def profiles(areas: pd.DataFrame) -> None:
    typed = areas[areas["confidence"] == "high"].copy()
    typed["price_pct"] = (np.exp(typed["price_vs_la"]) - 1) * 100
    panels = [("price_pct", "Price vs. similar\nLA listings (%)", False),
              ("short_stay_share", "Short stays\n(under 30 nights)", True),
              ("entire_home_share", "Entire homes", True),
              ("pro_host_share", "Professional hosts\n(10+ listings)", True),
              ("pool_share", "Pool", True),
              ("beach_share", "Beach access", True)]
    rng = np.random.default_rng(C.SEED)
    fig, axes = plt.subplots(1, len(panels), figsize=(12, 3.6), sharey=True)
    for ax, (col, title, pct) in zip(axes, panels):
        for i, t in enumerate(C.TYPES):
            v = typed.loc[typed.market_type == t, col].to_numpy() * (100 if pct else 1)
            ax.scatter(v, i + rng.uniform(-0.2, 0.2, len(v)), s=9, color=C.TYPE_COLOR[t], alpha=0.35, lw=0, zorder=2)
            ax.scatter(np.median(v), i, s=70, color=C.TYPE_COLOR[t], edgecolor="white", lw=1.8, zorder=3)
        ax.set_title(title, fontsize=10, loc="left")
        ax.grid(axis="x"); ax.set_axisbelow(True)
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        if col == "price_pct":
            ax.axvline(0, color=C.MUTED, lw=0.8, zorder=1)
        else:
            ax.set_xlim(-3, 103); ax.set_xticks([0, 50, 100]); ax.set_xticklabels(["0%", "50%", "100%"])
    axes[0].set_yticks(range(len(C.TYPES))); axes[0].set_yticklabels(C.TYPES)
    axes[0].invert_yaxis()
    fig.suptitle("What sets each type apart (small dots = neighbourhoods, large dot = type median)",
                 x=0.01, ha="left", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    C.save(fig, "market_type_profiles.png", web=True)
    plt.close(fig)


def city_line() -> None:
    bins = pd.read_csv(C.OUT / "city_line_bins.csv")
    rd = pd.read_csv(C.OUT / "city_line_rd.csv").set_index("outcome")
    pl = pd.read_csv(C.OUT / "city_line_placebo.csv")
    fig, (a, b) = plt.subplots(1, 2, figsize=(11.5, 4.2), gridspec_kw={"width_ratios": [1.25, 1]})
    a.axvspan(-0.15, 0.15, color=C.BG_ALT, lw=0, zorder=0)
    a.axvline(0, color=C.INK, lw=1.1, zorder=1)
    x = bins["km_from_line"]
    series = [("short", "Short stays", C.ACCENT, "o"), ("hsr", "Shows a City registration no.", C.WARM, "s"),
              ("entire", "Entire homes", C.MUTED, "D")]
    for col, name, color, m in series:
        for side in (x < 0, x > 0):
            a.plot(x[side], bins.loc[side, col] * 100, color=color, lw=2, zorder=2)
        a.scatter(x, bins[col] * 100, color=color, s=30, marker=m, edgecolor="white", lw=1.2, zorder=3, label=name)
    a.errorbar(x, bins["short"] * 100, yerr=[(bins["short"] - bins["short_ci_low"]) * 100, (bins["short_ci_high"] - bins["short"]) * 100],
               fmt="none", ecolor=C.ACCENT, lw=1, zorder=2)
    a.set_ylim(0, 100); a.set_yticks([0, 25, 50, 75, 100]); a.set_yticklabels([f"{v}%" for v in (0, 25, 50, 75, 100)])
    a.set_xlim(-3.05, 3.05)
    a.set_xlabel("Distance to the City of LA line (km)   ← inside the City · outside →")
    a.set_ylabel("Share of listings")
    a.grid(axis="y"); a.set_axisbelow(True)
    a.legend(loc="center right", bbox_to_anchor=(1.0, 0.36), fontsize=9)
    a.text(0.0, 101, "  ±150 m left out (locations are moved up to 150 m)", fontsize=8, color=C.INK_SOFT, va="bottom", ha="center")
    a.set_title("Listings by distance to the line (250 m bins, 95% CI)", fontsize=11, loc="left", pad=16)

    rows = [("short", "Short stays", C.ACCENT), ("short_entire_homes", "Short stays, entire homes only", C.ACCENT),
            ("hsr", "Shows a City registration no.", C.WARM), (None, "Housing: should not jump", None),
            ("entire", "Entire home", C.MUTED), ("pool", "Pool", C.MUTED), ("pro", "Professional host", C.MUTED),
            (None, "Fake lines: should not jump", None)]
    est = [(rd.loc[k, "jump"], rd.loc[k, "ci_low"], rd.loc[k, "ci_high"]) if k else None for k, _, _ in rows]
    for _, r in pl[pl.test == "fake line"].iterrows():
        rows.append(("fake", r["where"].replace(" the City", ""), C.MUTED))
        est.append((r["estimate"], r["ci_low"], r["ci_high"]))
    y = np.arange(len(rows))[::-1]
    for yi, (k, name, color), e in zip(y, rows, est):
        if e is None:
            b.text(-78, yi, name, fontsize=9, color=C.INK_SOFT, style="italic", va="center")
            continue
        v, lo, hi = (np.array(e) * 100)
        b.plot([lo, hi], [yi, yi], color=color, lw=2, solid_capstyle="round")
        b.scatter(v, yi, s=60, color=color, edgecolor="white", lw=1.6, zorder=3)
        b.text(hi + 3, yi, f"{v:+.0f} [{lo:+.0f}, {hi:+.0f}]", fontsize=8.5, va="center", color=C.INK)
    b.axvline(0, color=C.MUTED, lw=0.8)
    b.set_yticks([yi for yi, e in zip(y, est) if e is not None])
    b.set_yticklabels([n for (k, n, c), e in zip(rows, est) if e is not None], fontsize=9)
    b.tick_params(axis="y", length=0); b.spines["left"].set_visible(False)
    b.set_xlim(-80, 100)
    b.set_xlabel("Jump at the line, outside minus inside (percentage points)")
    b.set_title("Jump at the line, 1 km each side (95% CI)", fontsize=11, loc="left", pad=16)
    fig.suptitle("At the City of LA line, short stays jump; the housing does not", x=0.01, ha="left", fontsize=13, weight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    C.save(fig, "market_city_line.png", web=True)
    plt.close(fig)


def model_choice() -> None:
    k = pd.read_csv(C.OUT / "k_selection.csv")
    ev = pd.read_csv(C.OUT / "evaluation.csv")
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(12, 3.5), gridspec_kw={"width_ratios": [1, 1, 1.3]})
    a.errorbar(k["k"], k["silhouette"], yerr=[k["silhouette"] - k["sil_ci_low"], k["sil_ci_high"] - k["silhouette"]],
               color=C.ACCENT, lw=2, marker="o", ms=6, mec="white", mew=1.4, capsize=0, elinewidth=1)
    a.set_ylim(0, 0.3); a.set_ylabel("Silhouette (higher = better)")
    b.fill_between(k["k"], k["stability_ari_p05"], k["stability_ari_p95"], color=C.ACCENT, alpha=0.12, lw=0)
    b.plot(k["k"], k["stability_ari_median"], color=C.ACCENT, lw=2, marker="o", ms=6, mec="white", mew=1.4)
    b.set_ylim(0, 1); b.set_ylabel("Bootstrap stability (ARI)")
    for ax, t in ((a, "Separation by K (95% CI)"), (b, "Stability by K (median, 5–95%)")):
        ax.axvline(5, color=C.MUTED, lw=0.8, zorder=0); ax.set_xticks(k["k"]); ax.set_xlabel("Number of types K")
        ax.set_title(t, fontsize=11, loc="left"); ax.grid(axis="y"); ax.set_axisbelow(True)
    b.text(5.15, 0.05, "K = 5", fontsize=9, color=C.INK_SOFT)
    names = {"baseline": "Baseline: raw features", "first pass": "First pass: standardized", "ours": "Ours: shrunk + price index"}
    colors = {"baseline": C.WARM, "first pass": C.MUTED, "ours": C.ACCENT}
    metrics = [("silhouette", "sil_ci_low", "sil_ci_high", "Silhouette"),
               ("stability_ari_mean", "stability_ari_p025", "stability_ari_p975", "Stability (ARI)"),
               ("quarter_ari_jun", None, None, "Jun vs. Sep (ARI)")]
    for j, (m, lo, hi, lab) in enumerate(metrics):
        for i, (_, r) in enumerate(ev.iterrows()):
            key = r["method"].split(":")[0]
            yy = j * 4 + (2 - i)
            if lo:
                c.plot([r[lo], r[hi]], [yy, yy], color=colors[key], lw=2, solid_capstyle="round")
            c.scatter(r[m], yy, s=55, color=colors[key], edgecolor="white", lw=1.5, zorder=3,
                      label=names[key] if j == 0 else None)
            c.text((r[hi] if hi else r[m]) + 0.025, yy, f"{r[m]:.2f}", fontsize=8.5, va="center")
    c.set_yticks([j * 4 + 1 for j in range(3)]); c.set_yticklabels([m[3] for m in metrics])
    c.tick_params(axis="y", length=0); c.spines["left"].set_visible(False)
    c.set_xlim(0, 1.08); c.grid(axis="x"); c.set_axisbelow(True); c.invert_yaxis()
    c.legend(loc="upper right", fontsize=8.5)
    c.set_title("Baseline vs. ours at K = 5", fontsize=11, loc="left")
    fig.suptitle("Choosing the number of market types, and what the better features buy", x=0.01, ha="left", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    C.save(fig, "market_k_selection.png")
    plt.close(fig)


def main() -> None:
    areas = pd.read_parquet(C.INTERIM / f"areas_{C.SNAP}.parquet")
    geo = C.load_geo()
    types_map(areas, geo)
    profiles(areas)
    city_line()
    model_choice()
    regions_map(areas, geo)


if __name__ == "__main__":
    main()
