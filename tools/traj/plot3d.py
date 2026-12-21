#!/usr/bin/env python3
"""A simulated flight in 3D: the true path coloured by speed, the estimate, the planned table, the gates' openings and,
once the flight is over, the position errors over time with their RMSE.

    pixi run plot3d                              the newest scenario run, in a window (drag to rotate)
    pixi run plot3d ATTEMPT_DIR [--out F.png]    that attempt_NN folder; --out writes a picture and opens no window

Reads the attempt's truth_*.csv (sim/tools/rec_truth.py) and its run's bundle.json. A flight still in the air plots so far.
"""
import argparse
import glob
import json
import os
import sys

import matplotlib
import matplotlib.colors
import matplotlib.ticker
import numpy as np
import pandas as pd

HALF = 0.749      # m, half a gate's opening (sim/tools/gates.py)
INK, MUTED, GRID = "#191919", "#666666", "#dddddd"
ERROR, ESTIMATE = "#257de0", "#ec4647"
SPEED = matplotlib.colors.LinearSegmentedColormap.from_list("speed", ["#84b9f3", "#257de0", "#0e3d7e"])     # slow light, fast dark


def truth(att):
    """The attempt's recording: truth_gz.csv in flight, renamed truth_<run>.csv by tools/scenario.py at the end; None without one."""
    found = [f for f in glob.glob(os.path.join(att, "truth_*.csv")) if not f.endswith(".motors.csv")]
    return max(found, key=os.path.getmtime, default=None)


def newest():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    import localcfg
    root = localcfg.expand(localcfg.get("results", "~/aigp_results"))
    found = [f for f in map(truth, glob.glob(os.path.join(root, "*", "*", "attempt_*"))) if f]
    if not found:
        sys.exit(f"no attempt_*/truth_*.csv under {root}: give the attempt's folder")
    return os.path.dirname(max(found, key=os.path.getmtime))


def neu(d):
    """North, east, up of a frame's pn, pe, pd (down)."""
    return d.pn.to_numpy(), d.pe.to_numpy(), -d.pd.to_numpy()


def errors(run, true, est):
    """(time since COURSE began, {name: |position error|}) against the reference the law tracked (csv/course.csv x_d), as
    sim/tools/track.py; None in flight: the csv is exported when the flight is over."""
    path = os.path.join(run, "csv", "course.csv")
    if not os.path.isfile(path):
        return None
    c = pd.read_csv(path)
    k = true.t.between(c.t_mono_s.iloc[0], c.t_mono_s.iloc[-1])
    t, p = true.t[k].to_numpy(), true.loc[k, ["pn", "pe", "pd"]].to_numpy()
    ref = np.column_stack([np.interp(t, c.t_mono_s, c[a]) for a in ("x_d_n", "x_d_e", "x_d_d")])
    e = np.column_stack([np.interp(t, est.t, est[a]) for a in ("pn", "pe", "pd")])
    return t - t[0], {"tracking (true - plan)": np.linalg.norm(p - ref, axis=1),
                      "control (estimate - plan)": np.linalg.norm(e - ref, axis=1),
                      "estimation (estimate - true)": np.linalg.norm(e - p, axis=1)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("attempt", nargs="?", help="an attempt_NN folder (default: the newest)")
    ap.add_argument("--out", help="write this picture instead of opening a window")
    a = ap.parse_args()
    if a.out:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Line3DCollection

    att = a.attempt or newest()
    bundles = sorted(glob.glob(os.path.join(att, "runs", "*", "bundle.json")))
    if not bundles:
        sys.exit(f"no runs/*/bundle.json in {att}")
    with open(bundles[-1], encoding="utf-8") as fh:
        b = json.load(fh)
    csv = truth(att)
    if not csv:
        sys.exit(f"no truth_*.csv in {att}")
    d = pd.read_csv(csv, on_bad_lines="skip").dropna()     # the last line may be half written
    true, est = d[d.src == "truth"].sort_values("t"), d[d.src == "est"].sort_values("t")
    if len(true) < 2:
        sys.exit(f"no true positions in {csv} yet")
    plan = pd.read_csv(b["guidance"]["course"]["se3"]["table"])

    err = errors(os.path.dirname(bundles[-1]), true, est)
    plt.rcParams.update({"font.size": 10, "text.color": INK, "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
                         "axes.edgecolor": GRID, "axes.spines.top": False, "axes.spines.right": False})
    fig = plt.figure(figsize=(13, 10 if err else 7.5))
    floor = 0.29 if err else 0.0               # the error panels' share of the height
    ax = fig.add_axes([0, floor, 1, 0.94 - floor], projection="3d", computed_zorder=False)
    for g in b["est"]["gates"]:
        c, n = np.array(g["p"]) * [1, 1, -1], g["axis"]
        side = HALF * np.array([-n[1], n[0], 0.0]) / np.hypot(n[0], n[1])
        up = np.array([0.0, 0.0, HALF])
        ax.plot(*np.array([c - side - up, c + side - up, c + side + up, c - side + up, c - side - up]).T, color=INK, lw=2, zorder=4)
        ax.plot(*np.array([c - up, c * [1, 1, 0]]).T, color="0.75", lw=1, zorder=1)      # down to the ground, to read its height
        ax.text(*(c + up), g["label"] + "  ", ha="right", va="center", weight="bold", zorder=5)
    p = np.column_stack(neu(true))
    v = np.linalg.norm(true[["vn", "ve", "vd"]].to_numpy(), axis=1)
    path = Line3DCollection(np.stack([p[:-1], p[1:]], axis=1), array=v[:-1], cmap=SPEED, linewidth=5, zorder=2)
    ax.add_collection3d(path)
    ax.plot(*neu(plan), color=INK, lw=1.8, ls=(0, (4, 4)), label="plan", zorder=3.5)      # on top: the estimate shows between dashes
    ax.plot(*neu(est), color=ESTIMATE, lw=1.4, label="estimate", zorder=3)
    ax.set(xlabel="north (m)", ylabel="east (m)", zlabel="up (m)")
    ax.set_zlim(bottom=0)
    ax.invert_yaxis()                          # north, east, up is left-handed: flipped, so that turns are not mirrored
    ax.set_box_aspect([np.ptp(lim) for lim in (ax.get_xlim(), ax.get_ylim(), ax.get_zlim())], zoom=1.45)      # metres equal
    ax.view_init(elev=36, azim=-76)
    ax.xaxis.labelpad = 14
    ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(5))
    ax.zaxis.set_major_locator(matplotlib.ticker.MaxNLocator(2))
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.set_pane_color((1, 1, 1, 0))
        axis._axinfo["grid"].update(color=GRID, linewidth=0.6)      # matplotlib has no public setter for a 3D grid
    for artist in (*ax.lines, *ax.collections):
        artist.set_clip_on(False)              # the zoomed course is wider than the square matplotlib clips a 3D view to
    fig.text(0.05, 0.965, "/".join(os.path.abspath(att).split(os.sep)[-3:]), size=14, weight="bold", va="center")
    fig.legend(*ax.get_legend_handles_labels(), loc="center left", bbox_to_anchor=(0.045, 0.932), ncols=2, frameon=False)
    bar = fig.colorbar(path, cax=fig.add_axes([0.72, 0.955, 0.23, 0.012]), orientation="horizontal")
    bar.set_label("true path: speed (m/s)")
    bar.outline.set_visible(False)
    first = None
    for i, (name, e) in enumerate(err[1].items() if err else ()):
        first = q = fig.add_axes([0.05 + 0.31 * i, 0.06, 0.28, 0.17], sharex=first, sharey=first)
        rms = np.sqrt(np.mean(e ** 2))
        q.fill_between(err[0], e, color=ERROR, alpha=0.12, lw=0)
        q.plot(err[0], e, lw=1.2, color=ERROR)
        q.axhline(rms, color=INK, lw=1, ls="--")
        q.text(0, 1.18, name, transform=q.transAxes, weight="bold")
        q.text(0, 1.05, f"RMSE {rms:.3f} m (dashed), max {e.max():.3f} m", transform=q.transAxes, color=MUTED)
        q.set(xlabel="time on the course (s)", ylabel="error (m)" if i == 0 else "", xlim=(0, err[0][-1]), ylim=(0, None))
        q.grid(axis="y", color=GRID, lw=0.6)
        q.tick_params(length=0)
    if a.out:
        fig.savefig(a.out, dpi=150)
        print(a.out)
    else:
        plt.show()


if __name__ == "__main__":
    main()
