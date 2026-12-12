# Simulator Testing & Verification Guide

> **Notice:** `sensor_simulator` generates **simulated engineering test data only**. It is not
> a medical device, does not represent validated clinical pathologies, and must never be used
> to claim clinical validity.

## Package Layout

```text
sensor_simulator/
  sensor_simulator/
    config/      # MovementConfig, SegmentGeometry, NoiseConfig, TransmissionConfig, SimulationConfig
    generators/  # Minimum-jerk C2 trajectory planner & SessionSimulator
    models/      # Planar leg kinematics & IMUSensorModel (3-axis accel + gyro)
    scenarios/   # 7 configurable engineering test scenarios
    exporters/   # Local CSV/JSON exporters & Matplotlib inspection plots
    clients/     # BackendClient speaking /api/v1 & Sensor Data Contract v1.0
    cli.py       # python -m sensor_simulator
```

## Kinematics & Coordinate-Frame Limitations

- **World frame `W`:** `X` anterior, `Y` subject's left, `Z` up; gravity `g_W = (0, 0, -9.80665) m/s²`.
- **Segment frame `S`:** `x` distal along segment, `z` outward from anterior skin, `y` subject's left (flexion axis).
- **Specific force:** Accelerometers output `a - g` (a stationary upright sensor reads `+g` on world `Z`).
- **Known simplifications:**
  - Purely sagittal-plane motion (no abduction/adduction or axial rotation).
  - Fixed hip joint (trunk and chair motion ignored) and ideal hinge knee joint (no roll-glide translation).
  - Soft-tissue artefact is not modelled beyond static mounting rotation (`MountingConfig`).
  - Bilateral mode runs the same trajectory on left and right limbs with independent sensor noise/bias.

## CLI Commands (Windows PowerShell)

```powershell
# List all 7 engineering test scenarios
python -m uv run python -m sensor_simulator scenarios

# Mode A: Generate locally (CSV + JSON + Matplotlib PNG)
python -m uv run python -m sensor_simulator run `
  --scenario normal --repetitions 5 --sampling-rate 50 --seed 42 `
  --output both --output-dir data/simulated --plot data/simulated/normal.png

# Mode B: Stream directly to the running FastAPI backend (/api/v1)
python -m uv run python -m sensor_simulator run `
  --scenario normal --repetitions 10 --sampling-rate 50 --seed 7 `
  --send-to-api --close-session
```

### Example Output
```text
[SIMULATED] scenario=normal seed=7 fs=50.0Hz reps=3 duration=15.00s samples=1502
API transmission: session=b6f1a73c-013c-4f50-9c23-271deb30bb0c batches_ok=8 batches_failed=0 inserted=1502 duplicates=0 verified_stored=1502
```

## Configurable Scenarios

| Scenario | Purpose (Engineering Test Only) |
|----------|---------------------------------|
| `normal` | Repeatable seated flexion/extension (90° → 5° → 90°) with low noise |
| `reduced_rom` | Lower max flexion (60° → 20°) with consistent repetitions |
| `variable_speed` | Asymmetric & varying extension/flexion speeds and rest intervals |
| `inconsistent` | Per-rep ROM jitter and irregular repetition timing |
| `sensor_noise` | Elevated accel/gyro Gaussian noise and constant/random sensor bias |
| `pauses` | Mid-extension pauses, interrupted repetitions, and extended rests |
| `transmission_issues` | Dropped samples (2%), burst gaps (2 × 0.5 s), and timestamp jitter |

## Running Automated Tests

```powershell
# Unit + PostgreSQL E2E tests
$env:TEST_DATABASE_URL="postgresql+psycopg://postgres:@127.0.0.1:<port>/kneepulse_test"
python -m uv run pytest sensor_simulator/tests -v
python -m uv run ruff check sensor_simulator
```
