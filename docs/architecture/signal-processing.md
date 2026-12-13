# Signal Processing Architecture (`processing/`)

Algorithm version: `0.1.0`  
Package: `kneepulse-processing` (`processing/processing/`)

> **Validation Notice:** Synthetic and analytical benchmarks verify mathematical correctness and
> noise/gap handling of the signal-processing pipeline. They do **not** constitute clinical
> validation against human optical motion capture or physical ESP32/IMU hardware.

## Pipeline Stages

Raw readings stored in `raw_sensor_samples` are never modified. The processing module reads
raw thigh and shank streams and produces `SessionProcessingResult` records persisted separately
in `processed_session_metrics`.

```mermaid
flowchart LR
  RAW["RawSensorSample rows"] --> VAL["1. Validation & Diagnostics"]
  VAL --> ALIGN["2. Uniform Time-Grid Alignment"]
  ALIGN --> FILT["3. Zero-Phase Butterworth Low-Pass"]
  FILT --> CAL["4. Quasi-Static Gyro Bias & Gravity Check"]
  CAL --> ORI["5. Adaptive Complementary Pitch & Knee Angle"]
  ORI --> REPS["6. Repetition Detection & Session Metrics"]
```

1. **Raw Validation (`validation.py`)**: checks required fields, finiteness, physical IMU bounds
   (`|accel| <= 200 m/s²`, `|gyro| <= 50 rad/s`), non-negative sequence/timestamps, sorts
   out-of-order packets, removes duplicate timestamps, estimates sampling rate from median positive
   `device_timestamp_ms` delta, and reports dropped-sample % and transmission gaps.
2. **Stream Alignment & Filtering (`filtering.py`)**: interpolates thigh and shank streams onto a
   shared uniform grid (`fs_hz`), tracks interpolated gap intervals via `gap_mask`, and applies
   a 4th-order zero-phase Butterworth low-pass filter (`cutoff = 6.0 Hz`, `scipy.signal.filtfilt`).
3. **Static Calibration (`calibration.py`)**: identifies quasi-static intervals using rolling
   standard deviations (bias-invariant), subtracts constant gyroscope bias per segment, and
   computes static gravity norm and initial sagittal pitch `atan2(-mean_ax, mean_az)`.
4. **Orientation & Knee Kinematics (`orientation.py`)**:
   - Coordinate convention: `x` distal along segment, `z` anterior outward, `y` subject's left
     (knee flexion axis); world gravity `g_W = (0, 0, -g)`.
   - Adaptive complementary filter per segment:
     $$\phi_k = (1 - w_k)(\phi_{k-1} + \omega_{y,k}\Delta t) + w_k \phi_{\text{acc},k}, \quad w_k = \frac{\Delta t}{\tau + \Delta t} \exp\!\left(-\left(\frac{|\|\mathbf{a}_k\| - g|/g}{\sigma_g}\right)^2\right)$$
     with default $\tau = 1.5\text{ s}$ and $\sigma_g = 0.15\text{ g}$, down-weighting accelerometer
     tilt during dynamic accelerations.
   - Relative knee flexion angle: $\theta_{\text{knee}} = \phi_{\text{shank}} - \phi_{\text{thigh}}$
     (optional `reference_knee_angle_deg` offset calibration).
   - Angular velocity ($\text{deg/s}$) and jerk ($\text{deg/s}^3$) computed after smoothing
     $\theta_{\text{knee}}$ at `4.0 Hz`.
5. **Repetition Detection & Metrics (`repetitions.py`)**: detects extension troughs via
   `scipy.signal.find_peaks(-theta, prominence=15°, distance=0.8s)`, trims static lead-in/rest
   edges using `|vel| >= 5 deg/s`, detects mid-stroke pauses (`|vel| < 3 deg/s` for `>= 0.5 s`
   inside the middle 70% of stroke amplitude), flags partial reps (`< 75%` median ROM when
   `reps >= 3`), and computes ROM, speeds, cadence, RMS smoothness jerk, and consistency score.

## Benchmark Results (Algorithm `0.1.0`, `fs = 50 Hz`)

Measured directly against analytical sinusoidal reference and all 7 `sensor_simulator` scenarios:

| Dataset / Scenario | Knee Angle RMSE (deg) | MAE (deg) | Max Abs Error (deg) | ROM Error (deg) | Expected Reps | Detected Reps |
|---|---|---|---|---|---|---|
| `analytical_sinusoid` | 0.3815 | 0.3306 | 0.6100 | 0.1820 | 4 | 4 |
| `normal` (seed 42) | 0.8011 | 0.6217 | 1.7471 | 0.1190 | 5 | 5 |
| `reduced_rom` (seed 42) | 0.6594 | 0.4323 | 1.8041 | 0.2730 | 5 | 5 |
| `variable_speed` (seed 2) | 0.8542 | 0.5761 | 3.2033 | 0.7290 | 5 | 5 |
| `inconsistent` (seed 3) | 0.8569 | 0.6480 | 2.2615 | 0.2560 | 6 | 6 |
| `sensor_noise` (seed 4) | 0.8032 | 0.6010 | 2.1718 | 0.7210 | 5 | 5 |
| `pauses` (seed 5) | 0.6661 | 0.4574 | 2.1718 | 0.2520 | 6 | 6 |
| `transmission_issues` (seed 6) | 1.5456 | 1.0508 | 5.0520 | 0.6360 | 5 | 5 |

External reference CSV datasets (paired IMU + optical/goniometer CSVs) can be evaluated via
`processing.benchmarks.load_reference_csv_dataset(...)` and `evaluate_against_ground_truth(...)`.
