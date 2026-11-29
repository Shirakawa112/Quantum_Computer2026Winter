"""Make article figures from the eight Shor run logs in results.json.

Import a new pasted log once with --import-log PATH. The resulting JSON is the
portable source for later rerenders and contains counts, not IBM job IDs.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch


HERE = Path(__file__).resolve().parent
VARIANTS = (
    ("15_dedicated", "N=15  dedicated  (a=2, r=4)", 8, 4, (0, 64, 128, 192)),
    ("15_generic", "N=15  generic  (a=2, r=4)", 4, 4, (0, 4, 8, 12)),
    ("21_dedicated", "N=21  dedicated  (a=4, r=3)", 3, 2, (0, 3, 5)),
    ("21_generic", "N=21  generic  (a=2, r=6)", 5, 5, (0, 5, 11, 16, 21, 27)),
)
HEADINGS = {
    "15専用シミュレーション": ("15_dedicated", "simulation"),
    "15専用実機": ("15_dedicated", "hardware"),
    "15汎用シミュレーション": ("15_generic", "simulation"),
    "15汎用実機": ("15_generic", "hardware"),
    "21専用シミュレーション": ("21_dedicated", "simulation"),
    "21専用実機": ("21_dedicated", "hardware"),
    "21汎用シミュレーション": ("21_generic", "simulation"),
    "21汎用実機": ("21_generic", "hardware"),
}
COUNT_RE = re.compile(r"^([01]+):\s+(\d+)\s+phase=")
SHOTS_RE = re.compile(r"shots=(\d+)")
GATES_RE = re.compile(
    r"ISA (?:circuit )?depth=(\d+), two-qubit depth=(\d+), two-qubit gates=(\d+)"
)
OMITTED_RE = re.compile(r"^\.\.\. (\d+) more outcomes")


def import_log(path: Path, destination: Path) -> None:
    """Extract the measurements; retain the number and mass of omitted bins."""
    results: dict = {key: {} for key, *_ in VARIANTS}
    current = None
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line.startswith("・"):
            heading = line.removeprefix("・").strip()
            current = HEADINGS.get(heading)
            if current:
                variant, mode = current
                results[variant][mode] = {"counts": {}, "omitted_bins": 0}
            continue
        if current is None:
            continue
        variant, mode = current
        run = results[variant][mode]
        if match := SHOTS_RE.search(line):
            run["shots"] = int(match.group(1))
        if match := GATES_RE.search(line):
            run["isa_depth"] = int(match.group(1))
            run["two_qubit_depth"] = int(match.group(2))
            run["two_qubit_gates"] = int(match.group(3))
        if match := COUNT_RE.match(line):
            run["counts"][match.group(1)] = int(match.group(2))
        if match := OMITTED_RE.match(line):
            run["omitted_bins"] = int(match.group(1))

    for key, _, phase_qubits, work_qubits, _ in VARIANTS:
        results[key]["control_qubits"] = phase_qubits
        results[key]["work_qubits"] = work_qubits
        for mode in ("simulation", "hardware"):
            if mode not in results[key]:
                raise ValueError(f"Missing section: {key} {mode}")
            run = results[key][mode]
            if "shots" not in run:
                raise ValueError(f"Missing shots: {key} {mode}")
            run["omitted_shots"] = run["shots"] - sum(run["counts"].values())
            if run["omitted_shots"] < 0:
                raise ValueError(f"Counts exceed shots: {key} {mode}")
            if run["omitted_shots"] and not run["omitted_bins"]:
                raise ValueError(f"Unexplained missing counts: {key} {mode}")
            if mode == "hardware" and "two_qubit_gates" not in run:
                raise ValueError(f"Missing ISA metrics: {key}")
    destination.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")


def style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 12,
        "axes.labelsize": 10,
        "figure.facecolor": "#ffffff",
        "axes.facecolor": "#ffffff",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "svg.fonttype": "none",
        "savefig.dpi": 220,
    })


def save(fig, stem: str, output: Path) -> None:
    fig.savefig(output / f"{stem}.png", bbox_inches="tight", pad_inches=0.15)
    fig.savefig(output / f"{stem}.svg", bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)


def resource_figure(results: dict, output: Path) -> None:
    labels = [label.replace("  ", "\n") for _, label, *_ in VARIANTS]
    keys = [key for key, *_ in VARIANTS]
    x = list(range(len(keys)))
    colors = ["#1f6f8b", "#70b6c7", "#b34c30", "#e3a176"]
    style()
    fig, (ax_gate, ax_bits) = plt.subplots(1, 2, figsize=(12, 5.2),
                                           gridspec_kw={"width_ratios": [1.3, 1]})
    fig.suptitle("Shor circuit resources on ibm_kingston", fontsize=16,
                 fontweight="bold", x=0.04, ha="left")
    gates = [results[key]["hardware"]["two_qubit_gates"] for key in keys]
    ax_gate.set_title(
        f"Generic / dedicated: N=15 {gates[1] / gates[0]:.1f}×  |  "
        f"N=21 {gates[3] / gates[2]:.0f}×",
        fontsize=11, pad=14,
    )
    ax_gate.bar(x, gates, color=colors, width=0.65)
    ax_gate.set_yscale("log")
    ax_gate.set_ylim(30, 40000)
    ax_gate.set_ylabel("Two-qubit gates (log scale)")
    ax_gate.set_xticks(x, labels)
    ax_gate.grid(axis="y", alpha=0.18)
    ax_gate.set_axisbelow(True)
    for i, gate_count in enumerate(gates):
        ax_gate.annotate(f"{gate_count:,}", (i, gate_count), xytext=(0, 6),
                         textcoords="offset points", ha="center", fontweight="bold")
    control = [results[key]["control_qubits"] for key in keys]
    work = [results[key]["work_qubits"] for key in keys]
    ax_bits.set_title("Control + work qubits", fontsize=11, pad=14)
    ax_bits.bar(x, control, color="#36546e", width=0.65, label="Control")
    ax_bits.bar(x, work, bottom=control, color="#c2d3df", width=0.65,
                label="Work")
    ax_bits.set_ylim(0, 14)
    ax_bits.set_ylabel("Qubits")
    ax_bits.set_xticks(x, labels)
    ax_bits.set_yticks(range(0, 15, 2))
    ax_bits.grid(axis="y", alpha=0.18)
    ax_bits.set_axisbelow(True)
    ax_bits.legend(frameon=False, loc="upper right")
    for i, (c, w) in enumerate(zip(control, work)):
        ax_bits.annotate(f"{c}+{w}={c+w}", (i, c+w), xytext=(0, 5),
                         textcoords="offset points", ha="center", fontweight="bold")
    fig.text(0.04, 0.015,
             "1024 shots each. N=21 circuits use different bases and orders; "
             "N=15 circuits use different control-register widths.",
             fontsize=9, color="#555e68")
    fig.tight_layout(rect=(0, 0.065, 1, 0.91), w_pad=3.0)
    save(fig, "circuit_resources", output)


def histogram_figure(results: dict, output: Path) -> None:
    style()
    fig, axes = plt.subplots(4, 2, figsize=(13.6, 12.5))
    fig.suptitle("Measured phase distributions", fontsize=17, fontweight="bold",
                 x=0.04, ha="left")
    axes[0, 0].set_title("Aer simulation", fontweight="bold")
    axes[0, 1].set_title("ibm_kingston hardware", fontweight="bold")
    for row, (key, label, phase_qubits, _, expected) in enumerate(VARIANTS):
        all_counts = [results[key][mode]["counts"] for mode in ("simulation", "hardware")]
        row_max = max(max(counts.values()) for counts in all_counts)
        for col, mode in enumerate(("simulation", "hardware")):
            ax = axes[row, col]
            run = results[key][mode]
            counts = run["counts"]
            denom = 2**phase_qubits
            bits = sorted(counts, key=lambda bitstring: int(bitstring, 2))
            xs = [int(bitstring, 2) / denom for bitstring in bits]
            heights = [counts[bitstring] for bitstring in bits]
            color = "#d48268" if "21_" in key else "#68abc0"
            dark = "#b34c30" if "21_" in key else "#1f6f8b"
            bar_colors = [dark if int(bitstring, 2) in expected else color
                          for bitstring in bits]
            ax.bar(xs, heights, width=0.77 / denom, color=bar_colors,
                   edgecolor="none", align="center")
            for bin_index in expected:
                ax.axvline(bin_index / denom, color="#56616d", linestyle=":",
                           linewidth=0.85, alpha=0.45, zorder=0)
            ax.set_xlim(-0.025, 1.0)
            ax.set_ylim(0, row_max * 1.18)
            ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
            ax.set_ylabel("Counts / 1024")
            ax.grid(axis="y", alpha=0.15)
            ax.set_axisbelow(True)
            ax.text(0.99, 0.95, label, transform=ax.transAxes, ha="right",
                    va="top", fontsize=11, fontweight="bold",
                    bbox=dict(facecolor="white", edgecolor="none", alpha=0.82))
            if run["omitted_bins"]:
                ax.text(0.99, 0.82,
                        f"{run['omitted_bins']} unlisted outcomes = "
                        f"{run['omitted_shots']} shots",
                        transform=ax.transAxes, ha="right", va="top", fontsize=9,
                        color="#4d5964",
                        bbox=dict(facecolor="white", edgecolor="none", alpha=0.82))
            if row == 3:
                ax.set_xlabel("Measured phase  (integer bitstring / 2^control qubits)")
    fig.legend(handles=[Patch(facecolor="#1f6f8b", label="Expected peak, N=15"),
                        Patch(facecolor="#b34c30", label="Expected peak, N=21"),
                        Line2D([], [], color="#56616d", linestyle=":",
                               label="Expected peak position")],
               loc="lower center", bbox_to_anchor=(0.5, 0.012), ncol=3, frameon=False)
    fig.text(0.04, 0.045,
             "Unlisted hardware outcomes are omitted from bars and summed in-panel; "
             "they are not treated as zero.", fontsize=9, color="#555e68")
    fig.tight_layout(rect=(0, 0.09, 1, 0.955), h_pad=2.0, w_pad=1.6)
    save(fig, "phase_histograms", output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--import-log", type=Path,
                        help="pasted UTF-8 text to extract into results.json")
    parser.add_argument("--output-dir", type=Path, default=HERE)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    data_path = args.output_dir / "results.json"
    if args.import_log:
        import_log(args.import_log, data_path)
    results = json.loads(data_path.read_text(encoding="utf-8"))
    resource_figure(results, args.output_dir)
    histogram_figure(results, args.output_dir)
    print(f"Created {args.output_dir / 'circuit_resources.png'}")
    print(f"Created {args.output_dir / 'phase_histograms.png'}")


if __name__ == "__main__":
    main()
