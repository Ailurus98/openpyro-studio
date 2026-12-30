# Fire, stars and smoke in Sky Run

## Using the simulation

Select **Photographic** for the full set of physical caches. Designer keeps the lightweight layout meshes and guide paths. Open an older .opyro file to regenerate its geometry. Meshes already baked into a .blend retain their original motion. The existing 51 cue identifiers, custom layers, camera, sound, show timing and build workflow remain available.

Use the optional `physics` object in a project or pass it to the existing MCP `configure_environment` command. Providing a new object replaces the previous physics settings. Pass an empty object to reset. Example for a project generated in Python

```python
from examples import sky_run
from openpyro import model

show = sky_run.project()
show["physics"] = {
    "quality": "high",
    "direction": 25,
    "tail": 2,
    "families": {
        "Willow": {"residual": 1.6, "spark_life": 1.1},
        "Flame Burst": {"breakup": 1.2, "cooling": 1.1},
        "Crossette": {"separation": 1.15}
    }
}
show = model.validate(show)
```

Keep `tail` at zero to preserve existing export duration. A positive tail gives the longest-lived gold grains and drifting smoke extra time after the final cue. It does not extend the primary ignition or insert cues. Blender caps the result at the project frame limit.

### Quality and cost

| Physics quality | Steps per strip | Fraction of fragment candidates | CPU jet grid, interior scale |
| --- | ---: | ---: | ---: |
| preview | 64 | 0.35 | 65 × 130 × 65 |
| high (default) | 128 | 1 | 100 × 200 × 100 |
| cinematic | 256 | 1 | 143 × 286 × 143 |

Explicit overrides win. These settings are independent of Blender's render quality. Cinematic increases temporal and volumetric sampling while keeping the full high-quality spark population. Doubling resolution costs roughly eight times as much field storage. A six-point fragment stores 136 bytes in its float32 cache before mesh conversion. A 400,000-fragment cap therefore permits about 52 MiB of these arrays alone. Blender geometry, primary paths and render buffers add to this.

### Controls

All values are finite numbers. Limits are inclusive. Integer counts reject fractions. Existing cue fields supply seed, size, drag, gravity and ember_life. The show controls wind speed, turbulence, irregularity, afterglow in seconds, smoke density and ember density. Family overrides use exact cue names. The atmosphere, steps, budget and tail apply to the show as a whole. Some controls apply only to the named type of motion.

| Field | High default | Range | Effect |
| --- | ---: | --- | --- |
| ignition | 0.022 | 0.002 to 0.08 | Star development time in seconds |
| delay | 0.025 | 0 to 0.08 | Activation spread in seconds, capped on very short cues |
| spin | 0.045 | 0 to 0.2 | Tangential launch velocity of radial stars |
| separation | 1 | 0.35 to 1.6 | Split impulse |
| mass_spread | 0.35 | 0 to 0.65 | Variation of aerodynamic response |
| speed_spread | 0.09 | 0 to 0.25 | Variation of launch speed |
| life_spread | 0.22 | 0 to 0.4 | Variation of primary lifetimes |
| burn_spread | 0.32 | 0 to 0.6 | Fuel fluctuations |
| fragmentation | 1 | 0 to 1 | Multiplier on ember density |
| spark_life | 1 | 0.2 to 2 | Fragment burn duration |
| residual | 1 | 0 to 2 | Extra duration for a sparse, seeded gold population |
| breakup | 1 | 0 to 2 | Reaction front tearing |
| jet_turbulence | 1 | 0 to 2 | Lateral jet distortion |
| buoyancy | 1 | 0 to 2 | Hot gas acceleration |
| cooling | 1 | 0.25 to 3 | Thermal loss |
| scale | 1 | 0.5 to 2 | Axial turbulence frequency |
| transition | 1 | 0 to 2 | Soot deposited by jet exhaust |
| resolution | 100 | 48 to 180 | CPU jet grid width in cells |
| direction | 0 | −180 to 180 | Degrees from positive X toward positive Y |
| gust | 0.16 | 0 to 1 | Coherent gust amplitude |
| shear | 0.035 | 0 to 0.1 | Wind gain with height |
| diffusion | 1 | 0.25 to 3 | Smoke spread |
| dissipation | 1 | 0.25 to 3 | Inverse smoke persistence multiplier |
| radius_spread | 0.046 | 0 to 0.15 | Pattern radius variation |
| thickness | 0.052 | 0 to 0.2 | Depth scatter relative to radius |
| missing | 0.032 | 0 to 0.15 | Baseline losses or early burnout before regional variation |
| regional | 0.045 | 0 to 0.15 | Coherent angular distortion |
| per_parent | 160 | 1 to 512 | Maximum child candidates per star |
| per_effect | 32000 | 1 to 100000 | Secondary cap per cue |
| budget | 400000 | 1 to 2000000 | Show cache limit for secondaries, including nozzle grains |
| steps | 128 | 64 to 512 | Multiple of 64. At 384 or higher, long strips use extra substeps up to 1024 for a target of 120 Hz |
| tail | 0 | 0 to 6 | Extra seconds available to survivors |

### Implementation and trade-offs

* `openpyro/transport.py` integrates a quadratic drag law relative to a time-varying curl field. A gravity half-step brackets analytic drag relaxation. Finite mass loss changes resistance. The authored coordinate system uses one cue radius and one strip duration. For duration T and an equivalent physical radius R, normalized gravity is 9.81 T²/R. The artist's sag and gravity controls set the normalized value. This is an effective scale per cue, not a single calibrated SI world.
* `openpyro/simulation.py` and `openpyro/embers.py` build 65-sample primary tracks. Bearing guides keep the existing identities. Peonies have short wakes, chrysanthemums have two speed populations, and heavy palm and willow stars resist drag longer. Rings and outlines have finite depth. Fountains stagger launch times. The five multi-break families and Crossette share parent motion until a fractional-step split. Opposing or group-centred impulses produce daughter velocities. Swarms, fans and spirals retain authored steering. Complex steering remains partly procedural.
* Seeded fuel knots, colour-dependent depletion and a staggered transition to the cue's end colour control the cores. Gold has sparse extended lifetimes. Strobes and crackle use irregular peaks. Each fragment starts at its interpolated parent position, inherits velocity and gets a six-knot trajectory. Light lost to fragmentation reduces the parent's remaining burn. This is an approximate fuel budget. It does not solve a closed energy or mass balance. The budget caps secondaries, preserving the authored primary population even when exhausted.
* `openpyro/combustion.py`, `openpyro/flames.py` and `examples/film_fire.py` separate the inlet and receding cutoff front. Four evolving spatial scales fold the volume. A parcel approximation derives gas age, velocity, consumed fraction, remaining fuel, reaction, heat and soot. Both paths share the nozzle trajectories and exhaust sampler. Cycles uses a procedural volume shader. Sky Run samples a 3D field and integrates it along rays. The two implementations differ in sampling and shading. This is a procedural flow approximation without a pressure solve or chemistry bake.
* `openpyro/atmosphere.py`, `openpyro/visuals.py`, `examples/film_smoke.py` and `examples/render_sky_run.py` retain smoke separately from the burning trajectories. Native smoke samples local wind at release and uses short drivers. Sky Run integrates midpoint advection, deforms the density field and deposits some late fragments. Both retain their existing lighting. Trails thin with depletion. Native curve gates include surviving fragments during post-roll.
* `openpyro/physics.py`, `model.py`, `service.py`, `mcp_server/server.py` and `schema.py` validate settings, handle older projects, account for cached particles during edits and expose the controls. Sampling is deterministic for a given seed and runtime. Do not expect bit-identical images across Blender versions or CPUs.

### Reproduction

Run from the repository root with the existing film dependencies plus psutil for profiling. For the paired benchmark, point `--root` at a separate checkout of commit `7965baf9`. The harness imports the selected checkout and writes the same twelve frames from each one. Use a fresh process for each measurement.

```sh
python -m unittest discover -s tests -v
python benchmarks/sky_physics.py dist/before --root ../openpyro-reference
python benchmarks/sky_physics.py dist/after
python tests/physics_studies.py
python examples/render_sky_run.py
```

The studies use the production renderer with a fixed pose and every other 30 fps sample. In order they show ignition, column shutdown, chrysanthemum, willow, peony, ring, butterfly, Crossette, overlapping smoke, golden finale, crosswind and residual willow. Slow the reel to 25% to isolate the motion. Frames are repeated or held during slow playback, with no synthesized intermediate physics.

## Earlier measurements for the 686-frame Physics cut

The test machine ran Windows 11 and Python 3.12.1 on an Intel Core i7-1355U. Sky Run uses CPU NumPy and Numba, with up to six Numba threads here. GPU utilization was not measured. Each column below is one run with the same 51 cues, authored seeds, camera, environment, 1920 × 1080 output, 30 fps clock and default settings. The reference uses the simulation and film code from `7965baf9`. The new engine uses High with no added tail. The new sampling distributions change individual particle identities.

| Metric | Reference | Updated |
| --- | ---: | ---: |
| Renderer construction including simulation caches | 3.551 s | 3.230 s |
| 12 frames, render only | 22.203 s | 11.294 s |
| First four jet frames | 17.393 s | 6.396 s |
| Other eight frames | 4.810 s | 4.898 s |
| Process CPU time for sample including PNG output | 100.78 s | 58.06 s |
| Peak process working set | 380.9 MiB | 381.9 MiB |
| Primary tracks | 7,164 | 7,188 |
| Secondary fragments | 193,376 | 187,744 |
| Jet grains | 490 | 426 |
| Smoke deposits | 2,895 | 3,284 |

`benchmarks/sky_physics.py` warms frames 21 and 533 before measuring frames 11, 21, 25, 32, 64, 264, 391, 478, 533, 635, 662 and 679. Cache construction fell by 9.1% and sampled rendering by 49.1%. Jet frames dominate this sample. The remaining eight took 1.8% longer, within the variation expected from a single run. The complete updated 686-frame film took 489 s including setup and encoding, with 441.3 MiB peak process working set. No matched full-length reference time was measured.

The pre-edit workspace already contained partial changes. Its initial cache build took 8.73 s with 7,164 paths, 192,085 fragments and 2,880 smoke deposits. Its warmed sample took 21.50 s including JPEG writes with a 457.5 MiB peak. The paired comparison above uses the GitHub revision and one consistent measurement method.

### What passed and what changed during review

* All 50 Python tests passed locally. `tests/test_dynamics.py` exercises catalog coverage, finite and bounded values, deterministic replay, inherited velocity, drag and wind response, split timing, thermal state, particle limits and configuration validation. For matched duration at 24, 30, 60 and 120 fps, the primary comparison uses NumPy's default relative tolerance with absolute tolerance 1e-8. Fragment positions must match exactly on the same runtime.
* Blender 4.5.17 and 5.2.5 passed the local Windows Blender, stage, graphics and waterfront checks and extension validation. Median seeking in the 64-cue profile measured 9.24 ms and 7.07 ms respectively, with builds of 4.195 s and 4.221 s. Local tests do not establish macOS or Linux compatibility.
* Early checks exposed integer drag handling, a short Designer path with no dust, budget rounding and a native curve cutoff that removed living grains. Those cases were corrected. `tests/graphics_checks.py` now checks post-roll visibility and expiry in Blender. The cache retains historical points until a cue is rebuilt or discarded so random access still works. Expired grains stop drawing. An exhausted budget can leave later cues without secondaries.
* `tests/physics_studies.py` produces the twelve isolated cases. In the opening comparison the long curling ribbon above the nozzle broke into shorter detached regions and a drifting exhaust plume. The revised field uses independent transverse disturbances to reduce the repeating corkscrew seen in early renders. Rings and the heart retain recognizable outlines. The gold finale branches into fading, falling clusters. Some dense cores still merge into bright patches and isolated residual smoke is hard to see after its illumination ends. The last frame of Sky Run retains the existing fade to black.

## Native ember and brightness calculations

The current source build adds two optional Rust functions to the primary solver shipped in 8.0.1. The grain solver advances six positions per ember. It splits groups of 4,096 or more across up to eight CPU threads. Daughter grains start from the same parent positions as in the NumPy implementation. The brightness function uses the same seeded fuel fluctuations and sputter draws to calculate light and heat over 65 samples. Older libraries can still accelerate primary trajectories because each function is detected separately.

Run `python scripts/build_transport.py` and then `python benchmarks/transport_compare.py --primary-only` to compare against the previous Rust solver on the same show. Omit the flag for a fully Python/NumPy baseline. The benchmark alternates the order, discards the first run of each variant and reports four-run medians. Use `OPENPYRO_TRANSPORT=numpy` before starting Blender to disable all native functions.

On Windows the median Sky Run cache build fell from 1.595 s to 1.239 s with the additional functions enabled. The 12 sampled 1080p frames matched exactly, with 7,055 primary tracks and 227,655 fragments. The additional functions run during simulation setup. They do not accelerate frame compositing or video encoding.
