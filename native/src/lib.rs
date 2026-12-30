type Vec3 = [f64; 3];

fn squared(v: Vec3) -> f64 {
    v[0] * v[0] + v[1] * v[1] + v[2] * v[2]
}

// Split gravity around exact quadratic relaxation. Return momentum lost to air.
fn advance(p: &mut Vec3, v: &mut Vec3, air: Vec3, gravity: f64, drag: f64, dt: f64) -> Vec3 {
    let before = *v;
    let half = gravity * (dt * 0.5);
    v[2] -= half;
    let relative = std::array::from_fn(|k| v[k] - air[k]);
    let divisor = 1.0 + dt * drag * squared(relative).sqrt();
    let mut loss = [0.0; 3];
    for k in 0..3 {
        let moved = air[k] + relative[k] / divisor;
        loss[k] = v[k] - moved;
        v[k] = moved;
    }
    v[2] -= half;
    for k in 0..3 {
        p[k] += (before[k] + v[k]) * (0.5 * dt);
    }
    loss
}

// Packed input rows: position, velocity, resistance, gravity, lifetime,
// ignition delay, split time (negative for none), impulse.
struct Star {
    p: Vec3,
    v: Vec3,
    drag: f64,
    gravity: f64,
    life: f64,
    delay: f64,
    split: f64,
    impulse: Vec3,
    air: Vec3,
}

fn air_at([x, y, z]: Vec3, time: f64, params: &[f64; 16], modes: &[[f64; 8]; 12]) -> Vec3 {
    let [_, _, _, _, _, _, wind, turbulence, gust, shear, cos, sin, scale, ..] = *params;
    let mut curl = [0.0; 3];
    for &[kx, ky, kz, w, phase, a, b, c] in modes {
        let wave = (x * kx + y * ky + z * kz + time * w + phase).sin();
        curl[0] += a * wave;
        curl[1] += b * wave;
        curl[2] += c * wave;
    }
    let gust = gust * (0.19 * x + 0.13 * y - 0.79 * time + (0.21 * time).sin()).sin();
    let speed = wind * (0.74 + shear * z.max(0.0)) * (1.0 + gust);
    let gain = 0.33 * turbulence;
    [
        (curl[0] * gain + speed * cos) * scale,
        (curl[1] * gain + speed * sin + 0.13) * scale,
        curl[2] * gain * scale,
    ]
}

fn integrate(
    rows: &[[f64; 14]],
    params: &[f64; 16],
    modes: &[[f64; 8]; 12],
    steps: usize,
    tracks: &mut [[Vec3; 65]],
) {
    let [cx, cy, cz, size, seconds, epoch, .., car_x, car_y, car_z] = *params;
    let carrier = [car_x, car_y, car_z];
    let mut stars: Vec<_> = rows
        .iter()
        .map(|r| Star {
            p: [r[0], r[1], r[2]],
            v: [r[3], r[4], r[5]],
            drag: r[6],
            gravity: r[7],
            life: r[8],
            delay: r[9],
            split: r[10],
            impulse: [r[11], r[12], r[13]],
            air: [0.0; 3],
        })
        .collect();
    let stride = steps / 64;
    let dt = 1.0 / steps as f64;
    let decay = 0.93_f64.powf(128.0 * dt);
    let mut wakes = vec![[0.0; 3]; 13 * 13 * 13];
    let mut deposits = vec![(0, [0.0; 3]); rows.len()];
    for (track, star) in tracks.iter_mut().zip(&stars) {
        track[0] = star.p;
    }
    for i in 0..steps {
        let start = i as f64 * dt;
        let end = (i + 1) as f64 * dt;
        let t = (i as f64 + 0.5) * dt;
        let time = epoch + seconds * t;
        for (index, s) in stars.iter_mut().enumerate() {
            if i % (2 * stride) == 0 {
                let [x, y, z] = [s.p[0] * size + cx, s.p[1] * size + cy, s.p[2] * size + cz];
                s.air = air_at([x, y, z], time, params, modes);
            }
            let [x, y, z] = s.p.map(|p| ((4.0 * p + 6.5) as usize).min(12));
            let cell = x * 169 + y * 13 + z;
            let mut local: Vec3 = std::array::from_fn(|k| s.air[k] + wakes[cell][k]);
            local[2] += 0.15 * (-4.0 * squared(s.p) - 2.0 * t).exp();
            let burn = (t - s.delay).max(0.0) / s.life;
            let mass = 0.21 + 0.79 * (1.0 - burn).max(0.0).powf(1.35);
            let inertia = mass.powf(0.72);
            let mut active = (end - s.delay).clamp(0.0, dt);
            if start <= s.split && s.split < end {
                let pre = s.split - start;
                advance(&mut s.p, &mut s.v, local, s.gravity, s.drag / inertia, pre);
                for k in 0..3 {
                    s.v[k] += s.impulse[k];
                }
                active -= pre;
                s.drag *= 1.55;
            }
            let loss = advance(
                &mut s.p,
                &mut s.v,
                local,
                s.gravity,
                s.drag / inertia,
                active,
            );
            deposits[index] = (
                cell,
                loss.map(|v| if t < s.life { v * mass * 0.065 } else { 0.0 }),
            );
            let wait = (s.delay - start).clamp(0.0, dt);
            for (p, c) in s.p.iter_mut().zip(carrier) {
                *p += wait * c;
            }
            if (i + 1) % stride == 0 {
                tracks[index][(i + 1) / stride] = s.p;
            }
        }
        // Every star reads the same previous grid. Accumulate in source order.
        for wake in &mut wakes {
            for v in wake {
                *v *= decay;
            }
        }
        for &(cell, loss) in &deposits {
            for (v, d) in wakes[cell].iter_mut().zip(loss) {
                *v += d;
            }
        }
        for &(cell, _) in &deposits {
            for v in &mut wakes[cell] {
                *v = v.clamp(-0.29, 0.29);
            }
        }
    }
}

/// # Safety
/// Buffers must be aligned, contiguous f64 arrays of the indicated lengths.
/// Output must be writable and disjoint from inputs for the duration of the call.
#[no_mangle]
pub unsafe extern "C" fn openpyro_solve_v1(
    n: usize,
    steps: usize,
    rows: *const [f64; 14],
    params: *const [f64; 16],
    modes: *const [[f64; 8]; 12],
    tracks: *mut [Vec3; 65],
) -> i32 {
    if !(1..=100000).contains(&n)
        || !(64..=1024).contains(&steps)
        || !steps.is_multiple_of(64)
        || rows.is_null()
        || params.is_null()
        || modes.is_null()
        || tracks.is_null()
    {
        return 1;
    }
    std::panic::catch_unwind(|| {
        integrate(
            std::slice::from_raw_parts(rows, n),
            &*params,
            &*modes,
            steps,
            std::slice::from_raw_parts_mut(tracks, n),
        );
    })
    .map_or(2, |_| 0)
}

// Independent secondary grains have no wake coupling. Each row contains
// origin, launch velocity, drag, release time and duration.
fn fly_grains(
    rows: &[[f64; 9]],
    params: &[f64; 16],
    modes: &[[f64; 8]; 12],
    mass: &[f64; 5],
    tracks: &mut [[Vec3; 6]],
) {
    let [cx, cy, cz, size, seconds, epoch, .., gravity, _, _] = *params;
    let center = [cx, cy, cz];
    for (&[x, y, z, vx, vy, vz, drag, release, duration], track) in rows.iter().zip(tracks) {
        let origin = [x, y, z];
        let mut pos = origin;
        let mut velocity = [vx, vy, vz];
        let world: Vec3 = std::array::from_fn(|k| origin[k] * size + center[k]);
        track[0] = origin;
        let dt = duration / 5.0;
        for (k, &m) in mass.iter().enumerate() {
            let xyz = std::array::from_fn(|j| world[j] + (pos[j] - origin[j]) * size);
            let time = epoch + (release + duration * (k as f64 * 0.2)) * seconds;
            let air = air_at(xyz, time, params, modes);
            advance(&mut pos, &mut velocity, air, 2.7 * gravity, drag / m, dt);
            track[k + 1] = pos;
        }
    }
}

/// # Safety
/// All pointers must be aligned, valid and disjoint. Rows and tracks
/// each contain n entries. The remaining arrays have fixed lengths.
#[no_mangle]
pub unsafe extern "C" fn openpyro_grains_v1(
    n: usize,
    rows: *const [f64; 9],
    params: *const [f64; 16],
    modes: *const [[f64; 8]; 12],
    mass: *const [f64; 5],
    tracks: *mut [Vec3; 6],
) -> i32 {
    if !(1..=2_000_000).contains(&n)
        || rows.is_null()
        || params.is_null()
        || modes.is_null()
        || mass.is_null()
        || tracks.is_null()
    {
        return 1;
    }
    std::panic::catch_unwind(|| {
        let input = std::slice::from_raw_parts(rows, n);
        let output = std::slice::from_raw_parts_mut(tracks, n);
        let (params, modes, mass) = (&*params, &*modes, &*mass);
        let workers = if n < 4096 {
            1
        } else {
            std::thread::available_parallelism()
                .map_or(1, usize::from)
                .min(8)
                .min(n / 2048)
        };
        if workers == 1 {
            fly_grains(input, params, modes, mass, output);
        } else {
            let chunk = n.div_ceil(workers);
            std::thread::scope(|scope| {
                for (src, dst) in input.chunks(chunk).zip(output.chunks_mut(chunk)) {
                    scope.spawn(move || fly_grains(src, params, modes, mass, dst));
                }
            });
        }
    })
    .map_or(2, |_| 0)
}

fn smooth(value: f64) -> f64 {
    let v = value.clamp(0.0, 1.0);
    v * v * (3.0 - 2.0 * v)
}

/// # Safety
/// The five fixed-length arrays must be aligned and valid for the call.
/// The two outputs must be writable and disjoint from all other buffers.
#[no_mangle]
pub unsafe extern "C" fn openpyro_burn_v1(
    params: *const [f64; 9],
    noise: *const [f64; 65],
    pulses: *const [f64; 65],
    energy: *mut [f64; 65],
    heat: *mut [f64; 65],
) -> i32 {
    if params.is_null() || noise.is_null() || pulses.is_null() || energy.is_null() || heat.is_null()
    {
        return 1;
    }
    let [life, power, variation, stutter, fade, burn, onset, seconds, ignition] = *params;
    let (noise, pulses, energy, heat) = (&*noise, &*pulses, &mut *energy, &mut *heat);
    for i in 0..65 {
        let t = i as f64 / 64.0;
        let a = t / life;
        let flick = noise[i];
        let modulation = if stutter != 0.0 {
            (0.21 + 1.28 * flick) * (0.04 + 1.6 * smooth((flick - 0.26) * 2.5))
        } else {
            0.64 + 0.63 * flick
        };
        let mut light = power * (1.0 + variation * (modulation - 1.0));
        if pulses[i] >= 0.0 {
            let pulse = 0.055 + 4.2 * pulses[i].powi(4);
            light *= 1.0 + variation * smooth((a - 0.64) / 0.2) * (pulse - 1.0);
        }
        light *= (-burn * a).exp() * smooth((1.0 - a) / fade);
        energy[i] = light * smooth((t - onset) * seconds / ignition);
        heat[i] = smooth((a - 0.12) / 0.78);
    }
    0
}
