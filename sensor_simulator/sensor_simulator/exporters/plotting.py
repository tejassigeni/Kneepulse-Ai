"""Matplotlib engineering inspection plots for simulated two-IMU sessions."""

from __future__ import annotations

from pathlib import Path

import matplotlib

from sensor_simulator.models.samples import SimulationResult


def plot_simulation(
    result: SimulationResult,
    *,
    limb_side: str | None = None,
    save_path: str | Path | None = None,
    show: bool = False,
) -> Path | None:
    """Render a 5-panel engineering inspection plot (thigh/shank accel + gyro + knee angle).

    Uses the non-interactive Agg backend when ``show=False`` so it works in headless CI.
    """
    if not show:
        matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt

    limb = limb_side or result.metadata["affected_limb"]
    thigh = result.stream("thigh", limb)
    shank = result.stream("shank", limb)
    gt = result.ground_truth

    t_thigh = thigh.device_timestamp_ms / 1000.0
    t_shank = shank.device_timestamp_ms / 1000.0

    fig, axes = plt.subplots(5, 1, figsize=(12, 12), sharex=True)
    fig.suptitle(
        f"KneePulse AI — SIMULATED Two-IMU Engineering Inspection "
        f"(scenario={result.metadata['scenario']}, limb={limb}, "
        f"fs={result.metadata['sampling_rate_hz']} Hz)",
        fontsize=12,
        fontweight="bold",
    )

    axis_labels = ("X", "Y", "Z")
    colors = ("#2563eb", "#16a34a", "#dc2626")

    def _plot_3axis(ax, t_arr, data, title: str, ylabel: str) -> None:
        for i in range(3):
            ax.plot(t_arr, data[:, i], label=axis_labels[i], color=colors[i], linewidth=1.0)
        ax.set_title(title, loc="left", fontsize=10)
        ax.set_ylabel(ylabel)
        ax.grid(True, alpha=0.3)
        ax.legend(loc="upper right", ncol=3, fontsize=8)

    _plot_3axis(axes[0], t_thigh, thigh.accel, "Thigh Accelerometer", "m/s²")
    _plot_3axis(axes[1], t_shank, shank.accel, "Shin (Shank) Accelerometer", "m/s²")
    _plot_3axis(axes[2], t_thigh, thigh.gyro, "Thigh Gyroscope", "rad/s")
    _plot_3axis(axes[3], t_shank, shank.gyro, "Shin (Shank) Gyroscope", "rad/s")

    axes[4].plot(gt.time_s, gt.knee_flexion_deg, color="#7c3aed", linewidth=1.6, label="Knee flexion")
    axes[4].set_title("Simulated Knee Flexion Angle (Ground Truth)", loc="left", fontsize=10)
    axes[4].set_ylabel("deg")
    axes[4].set_xlabel("Time (s)")
    axes[4].grid(True, alpha=0.3)
    axes[4].legend(loc="upper right", fontsize=8)

    fig.tight_layout(rect=(0, 0, 1, 0.97))

    out_path: Path | None = None
    if save_path is not None:
        out_path = Path(save_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out_path, dpi=140)
    if show:
        plt.show()
    plt.close(fig)
    return out_path
