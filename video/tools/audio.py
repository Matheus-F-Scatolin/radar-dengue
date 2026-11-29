"""Sound for the film, synthesised from nothing but numpy/scipy and the timeline the simulation exports.
Usage: audio.py timeline.json out.wav
Every event is placed from the simulation: cat steps, larvae dives, the mosquito's distance, pan and radial speed
per frame, gurney wheel bumps, the cat's second walk, the larvae in the pool. No recordings, no samples.
The film comes in two parts with room for the demo clip between them: part 1 is 0 .. 77.9 s, part 2 (the closing card) 77.9 .. 83.4 s (round 8: the answer after the question).
The film runs GAP seconds behind the engine's clock from the second walk on: the cards between them grew by one (round 7).
Both sides of that join fade to silence."""
import sys, json
import numpy as np
from scipy import signal
from scipy.io import wavfile

SR = 48000; DUR = 83.4; T_PART = 77.9; N = int(SR * DUR); t = np.arange(N) / SR
tl = json.load(open(sys.argv[1])); rng = np.random.default_rng(7)
GAP = 3.5   # the 2024 card: everything the engine places from the second walk on plays this much later
for k in ("cat2", "paw", "up", "map"): tl[k] += GAP
tl["steps2"] = [s + GAP for s in tl["steps2"]]; tl["dives2"] = [[a + GAP, d] for a, d in tl["dives2"]]
T_LIFT, T_LAND, T_STING = tl["lift"], tl["land"], tl["sting"]; T_CHASE, T_BITE, T_BLACK, T_HOSP, T_END = 20.0, 29.0, 35.0, 36.0, 42.0
T_CAT2, T_PAW, T_UP, T_MAP = tl["cat2"], tl["paw"], tl["up"], tl["map"]
L = np.zeros(N); R = np.zeros(N)

def noise(n=N): return rng.standard_normal(n)
def bp(x, lo, hi, order=2): return signal.sosfilt(signal.butter(order, [lo, hi], btype="band", fs=SR, output="sos"), x)
def lp(x, f, order=2): return signal.sosfilt(signal.butter(order, f, btype="low", fs=SR, output="sos"), x)
def hp(x, f, order=2): return signal.sosfilt(signal.butter(order, f, btype="high", fs=SR, output="sos"), x)
def ss(a, b, x): x = np.clip((x - a) / (b - a), 0, 1); return x * x * (3 - 2 * x)
def slow(rate, seed, n=N):  # smooth random curve 0..1 changing about `rate` times a second
    k = int(DUR * rate) + 4; pts = np.random.default_rng(seed).random(k); return np.interp(np.arange(n) / SR * rate, np.arange(k), pts)
def put(x, at, pan=0.0, gain=1.0):  # mix a mono event in at time `at` (s), equal-power pan -1..1
    i = int(at * SR); 
    if i >= N or i + len(x) <= 0: return
    x = x[: N - i]; a = (pan + 1) * np.pi / 4; L[i:i + len(x)] += x * np.cos(a) * gain; R[i:i + len(x)] += x * np.sin(a) * gain
def echo(x, delays=((0.11, 0.25), (0.23, 0.12)), tail=0.3):  # a little distance: two soft slaps
    y = np.concatenate([x, np.zeros(int(tail * SR))]); o = y.copy()
    for d, g in delays: k = int(d * SR); o[k:] += y[:-k] * g
    return o

# ---------------------------------------------------------------- the yard (0 .. sting)
yard = ss(0.0, 1.6, t) * (t < T_STING) + 0.85 * ss(T_CAT2 - 0.3, T_CAT2 + 1.4, t) * (1 - ss(T_UP + 0.3, T_UP + 3.2, t))   # ... and again for the cat at the pool, falling away as the camera lifts
# cicadas: a few voices, each a pulse train rattling a narrow band, swelling and resting
for k, (fc, rate, pan, g) in enumerate([(4300, 96, -0.6, 0.050), (5100, 118, 0.5, 0.040), (6200, 141, 0.1, 0.028), (3700, 83, 0.8, 0.022)]):
    ph = np.cumsum(rate * (1 + 0.03 * (slow(3, 10 + k) - 0.5)) / SR); pulse = np.exp(-((ph % 1.0) * 7.0)) 
    swell = 0.35 + 0.65 * ss(0.3, 0.7, slow(0.22, 20 + k)); v = bp(noise(), fc * 0.93, fc * 1.07) * pulse * swell * yard * g * 9
    a = (pan + 1) * np.pi / 4; L += v * np.cos(a); R += v * np.sin(a)
# air and a far street: brown-ish rumble with one car going by
air = lp(noise(), 320) * 0.05 + bp(noise(), 150, 900) * 0.012; car = np.exp(-((t - 9.5) / 2.6) ** 2) * bp(noise(), 90, 600) * 0.07
L += (air + car * 0.8) * yard; R += (lp(noise(), 320) * 0.05 + car * 1.0) * yard
# leaves moving in a light wind
wind = hp(lp(noise(), 6000), 1800) * (0.008 + 0.022 * ss(0.5, 0.9, slow(0.3, 31))) * yard; L += wind; R += np.roll(wind, 211)
# bem-te-vi (great kiskadee): three whistled notes, "bem - te - vi", from somewhere up in a tree
def bemtevi(base=1.0):
    out = []
    for (d, f0, f1, gap) in [(0.13, 2500, 2950, 0.07), (0.10, 3050, 2700, 0.05), (0.24, 3500, 2500, 0.0)]:
        n = int(d * SR); u = np.linspace(0, 1, n); f = (f0 + (f1 - f0) * u ** 0.7) * base; ph = 2 * np.pi * np.cumsum(f) / SR
        env = np.sin(np.pi * u) ** 0.6; s = (np.sin(ph) + 0.3 * np.sin(2 * ph) + 0.12 * np.sin(3 * ph)) * env * (1 + 0.25 * np.sin(2 * np.pi * 38 * u * d))
        out += [s, np.zeros(int(gap * SR))]
    return echo(np.concatenate(out))
for at, pan, g, b in [(2.3, 0.55, 0.050, 1.0), (3.4, 0.55, 0.045, 1.01), (7.9, -0.4, 0.028, 0.96), (12.6, 0.6, 0.04, 1.0), (18.6, 0.3, 0.05, 1.02), (23.5, -0.5, 0.03, 0.98), (27.2, 0.5, 0.03, 1.0), (T_CAT2 + 1.6, 0.5, 0.045, 1.0), (T_CAT2 + 7.3, -0.4, 0.03, 0.97), (T_CAT2 + 12.2, 0.55, 0.035, 1.01)]: put(bemtevi(b), at, pan, g)
# other small birds: short chirps
for k in range(18):
    at = rng.uniform(1.5, 30) if k < 11 else rng.uniform(T_CAT2 + 0.5, T_UP + 0.5); n = int(0.06 * SR); u = np.linspace(0, 1, n); f = rng.uniform(4200, 6500) * (1 + 0.25 * np.sin(u * rng.uniform(6, 14)))
    put(echo(np.sin(2 * np.pi * np.cumsum(f) / SR) * np.sin(np.pi * u) ** 2), at, rng.uniform(-0.9, 0.9), rng.uniform(0.006, 0.016))
# a dog, far off: barks are a falling buzz through two mouth resonances, dulled by distance
def bark():
    n = int(0.16 * SR); u = np.linspace(0, 1, n); f = 330 * (1.15 - 0.45 * u); ph = np.cumsum(f) / SR; src = (2 * (ph % 1) - 1) + 0.5 * rng.standard_normal(n)
    s = bp(src, 450, 900) + 0.6 * bp(src, 1100, 1700); return echo(lp(s * np.exp(-u * 3.5) * ss(0, 0.06, u), 1500), ((0.17, 0.35), (0.31, 0.2)), 0.5)
for at in [5.6, 5.95, 6.5, 14.8, 15.15, 24.4, 24.7, 25.3, T_CAT2 + 4.6, T_CAT2 + 4.95, T_CAT2 + 5.5]: put(bark(), at, -0.75, 0.035)

# ---------------------------------------------------------------- the cat (0 .. 20)
# paws in grass: a soft thump and a swish of blades; alternate sides
for k, st in enumerate(tl["steps"] + tl["steps2"]):
    n = int(0.16 * SR); u = np.linspace(0, 1, n); sw = bp(rng.standard_normal(n), 1800, 7000) * np.exp(-u * 9) * ss(0, 0.08, u); th = np.sin(2 * np.pi * 85 * u * 0.16 * (1 - 0.4 * u)) * np.exp(-u * 22)
    put(sw * 0.10 + th * 0.10, st, 0.25 if k % 2 else -0.25, 1.0)
# grass brushing past the whiskers, as loud as the cat is fast
sp = np.interp(t, np.arange(600) / 30.0, np.abs(np.array(tl["speed"])), right=0.0); sp = sp / (sp.max() + 1e-6)
br = bp(noise(), 2500, 9000) * (0.4 + 0.6 * slow(7, 41)) * sp * 0.035; L += br * (0.6 + 0.4 * slow(2, 42)); R += np.roll(br, 97) * (0.6 + 0.4 * slow(2, 43))
st2 = np.zeros(N)                                                          # the second walk has no speed track: the brushing follows the steps
for st in tl["steps2"]: st2 += np.exp(-((t - st) / 0.16) ** 2)
br = bp(noise(), 2500, 9000) * (0.4 + 0.6 * slow(7, 44)) * np.clip(st2, 0, 1) * 0.030; L += br * (0.6 + 0.4 * slow(2, 45)); R += np.roll(br, 97) * (0.6 + 0.4 * slow(2, 46))
# breath and the sniff over the water
for at, g in [(15.9, 0.05), (16.25, 0.07), (16.6, 0.06), (T_CAT2 + 9.0, 0.045), (T_CAT2 + 9.4, 0.06)]:
    n = int(0.17 * SR); u = np.linspace(0, 1, n); put(bp(rng.standard_normal(n), 1200, 4200) * np.sin(np.pi * u) ** 1.5, at, 0.0, g)

# ---------------------------------------------------------------- the water in the tyre (11.5 .. 20)
near = ss(11.5, 14.5, t) * (1 - ss(17.8, 19.5, t))
def drop(f, d=0.09):
    n = int(d * SR); u = np.linspace(0, 1, n); return np.sin(2 * np.pi * np.cumsum(f * (1 + 0.9 * u)) / SR) * np.exp(-u * 7) * ss(0, 0.05, u)
for k in range(46):
    at = rng.uniform(11.8, 19.0); put(drop(rng.uniform(380, 1100), rng.uniform(0.05, 0.12)), at, rng.uniform(-0.6, 0.6), 0.016 * float(np.interp(at, t[::4800], near[::4800])))
lap = bp(noise(), 250, 900) * (0.3 + 0.7 * slow(1.3, 51)) ** 2 * near * 0.03; L += lap; R += np.roll(lap, 331)
for at, dist in tl["dives"]:  # each larva that jerks down: a tiny tick, quieter with distance
    if 12.5 < at < 19.5: put(drop(rng.uniform(1500, 2600), 0.03), at, rng.uniform(-0.5, 0.5), 0.012 * min(1.0, 0.1 / max(dist, 0.03)))

# ---------------------------------------------------------------- the pool (the cat's second walk) and the lift-off
near2 = ss(T_CAT2 + 5.5, T_CAT2 + 8.5, t) * (1 - ss(T_UP + 0.2, T_UP + 1.6, t))
for k in range(34):
    at = rng.uniform(T_CAT2 + 6.0, T_UP + 0.8); put(drop(rng.uniform(300, 900), rng.uniform(0.05, 0.12)), at, rng.uniform(-0.6, 0.6), 0.013 * float(np.interp(at, t[::4800], near2[::4800])))
lap2 = bp(noise(), 200, 800) * (0.3 + 0.7 * slow(1.1, 52)) ** 2 * near2 * 0.028; L += lap2; R += np.roll(lap2, 331)
for at, dist in tl["dives2"]:
    put(drop(rng.uniform(1500, 2600), 0.03), at, rng.uniform(-0.5, 0.5), 0.012 * min(1.0, 0.1 / max(dist, 0.03)))
# something touches the water just out of frame: a plop, a small splash, two drips after it
n = int(0.22 * SR); u = np.linspace(0, 1, n)
put(drop(210, 0.16) * 1.0, T_PAW, 0.2, 0.11); put(bp(rng.standard_normal(n), 900, 5200) * np.exp(-u * 13) * ss(0, 0.03, u), T_PAW + 0.01, 0.2, 0.05)
put(drop(520, 0.08), T_PAW + 0.19, 0.3, 0.035); put(drop(760, 0.07), T_PAW + 0.34, 0.05, 0.025)
# the lift-off: air rushing softly past, opening up and thinning to almost nothing over the map
up = ss(T_UP, T_UP + 2.6, t) ** 1.5 * (1 - ss(T_UP + 2.9, T_MAP + 0.6, t))
rush = noise()
rush = lp(rush, 3200) * 0.6 + bp(rush, 400, 1400) * 0.5
tone_up = np.sin(2 * np.pi * np.cumsum(98 * (1 + 0.5 * ss(T_UP, T_UP + 3.6, t))) / SR) * 0.035 + np.sin(2 * np.pi * np.cumsum(147 * (1 + 0.5 * ss(T_UP, T_UP + 3.6, t))) / SR) * 0.02
L += (rush * 0.036 + tone_up * 0.8) * up; R += (np.roll(rush, 277) * 0.036 + tone_up * 0.8) * up
high = lp(noise(), 240) * 0.012 * ss(T_MAP - 1.0, T_MAP + 0.5, t) * (t < T_PART); L += high; R += np.roll(high, 613)   # over the map: only the air, far below hearing's foreground
# the closing card: one soft, low ping as the ring opens
def ping(f, d=2.6):
    n = int(d * SR); u = np.arange(n) / SR; x = (np.sin(2 * np.pi * f * u) + 0.3 * np.sin(2 * np.pi * 2 * f * u) * np.exp(-u * 3)) * np.exp(-u * 2.2) * ss(0, 0.02, u); return echo(x, ((0.19, 0.3), (0.38, 0.14)), 0.5)
put(ping(392.0), T_PART + 0.35, 0.0, 0.05); put(ping(587.3, 2.2), T_PART + 0.35, 0.0, 0.018)

# ---------------------------------------------------------------- the mosquito
# Wing tone near 520 Hz with harmonics. Loudness, pan and pitch come from the simulation each frame: distance to the lens,
# side of the lens, and radial speed. The physical Doppler shift at these speeds is under 1%, so it is exaggerated 12x to be heard.
mq = np.array(tl["mosq"]); ft = np.arange(len(mq)) / 30.0
dist = np.interp(t, ft, mq[:, 0]); pan = np.interp(t, ft, np.clip(mq[:, 1] * 1.6, -1, 1)); vr = np.interp(t, ft, mq[:, 2]); on = np.interp(t, ft, mq[:, 3]) * (t < T_LAND)
vr = lp(vr, 6, 1); pan = lp(pan, 8, 1)
f0 = 520 * (1 - 12 * vr / 343.0) * (1 + 0.035 * (slow(5, 61) - 0.5) + 0.012 * np.sin(2 * np.pi * 6.3 * t)) * (1 + 0.10 * ss(T_LIFT, T_LIFT + 0.4, t) * (1 - ss(T_LIFT + 0.4, T_LIFT + 1.5, t)))
f0 *= 1 - 0.12 * ss(T_LAND - 0.5, T_LAND, t)                                   # she slows the wings to settle
ph = 2 * np.pi * np.cumsum(f0) / SR
tone = np.sin(ph) + 0.62 * np.sin(2 * ph + 0.4) + 0.36 * np.sin(3 * ph + 1.1) + 0.2 * np.sin(4 * ph) + 0.1 * np.sin(5 * ph) + 0.05 * np.sin(7 * ph)
tone *= 1 + 0.25 * (slow(11, 62) - 0.5)
gate = lp(on, 30, 1); amp = np.minimum(0.045 / np.maximum(dist, 0.02), 1.6) * gate
amp *= np.where(t >= T_CHASE, 1.0, 0.75)
whine = tone * amp * 0.085; a = (pan + 1) * np.pi / 4; L += whine * np.cos(a); R += whine * np.sin(a)
# the tiny tap of the landing
n = int(0.03 * SR); put(bp(rng.standard_normal(n), 2000, 6000) * np.exp(-np.linspace(0, 1, n) * 9), T_LAND, 0.0, 0.03)

# hard cut: everything from the yard stops on the sting
cut = (t < T_STING).astype(float); k0 = int(T_STING * SR); cut[k0 - 96:k0] = np.linspace(1, 0, 96); L *= np.where(t < T_BLACK, cut, 1); R *= np.where(t < T_BLACK, cut, 1)

# ---------------------------------------------------------------- heartbeat (after the silence, through the title)
def beat(g):
    n = int(0.5 * SR); u = np.arange(n) / SR; s = np.zeros(n)
    for at, f, a in [(0.0, 52, 1.0), (0.27, 64, 0.7)]:
        v = np.clip(u - at, 0, None); s += a * np.sin(2 * np.pi * f * v * (1 - 0.6 * v)) * np.exp(-v * 16) * (u >= at) * ss(0, 0.012, v)
    return lp(s, 160) * g
bt = T_STING + 0.95; k = 0
while bt < T_HOSP - 0.25: put(beat(0.42 + 0.05 * min(k, 6)), bt, 0.0, 1.0); bt += 0.86 - 0.012 * min(k, 6); k += 1

# ---------------------------------------------------------------- hospital (36 .. 42) and the monitor into the end card
hosp = ((t >= T_HOSP) & (t < T_END)).astype(float); hf = hosp * 1.0
room = lp(noise(), 500) * 0.045 + 0.012 * np.sin(2 * np.pi * 120 * t) + 0.006 * np.sin(2 * np.pi * 240 * t) + 0.004 * np.sin(2 * np.pi * 60 * t) + bp(noise(), 2000, 5000) * 0.004
roll_ = bp(noise(), 70, 380) * (0.6 + 0.4 * slow(9, 71)) * 0.11 + bp(noise(), 900, 2400) * (0.3 + 0.7 * slow(14, 72)) * 0.012   # castors on vinyl
sq = np.sin(2 * np.pi * (2350 + 140 * np.sin(2 * np.pi * 2.9 * t)) * t) * np.clip(np.sin(2 * np.pi * 2.9 * t), 0, 1) ** 6 * 0.006   # one wheel squeaks
L += (room + roll_ + sq * 0.6) * hf; R += (np.roll(room, 601) + np.roll(roll_, 173) + sq) * hf
for bt_ in tl["bumps"]:  # floor joints under the wheels
    if T_HOSP <= bt_ < T_END - 0.05:
        n = int(0.09 * SR); u = np.linspace(0, 1, n); put((np.sin(2 * np.pi * 95 * u * 0.09) * 0.8 + bp(rng.standard_normal(n), 300, 2500) * 0.5) * np.exp(-u * 14), bt_, rng.uniform(-0.3, 0.3), 0.115)
        m_ = int(0.16 * SR); v = np.linspace(0, 1, m_); put(bp(rng.standard_normal(m_), 1800, 5200) * np.exp(-v * 9) * (0.6 + 0.4 * np.sin(2 * np.pi * 47 * v * 0.16)), bt_ + 0.012, rng.uniform(-0.4, 0.4), 0.022)  # the frame and the drip stand rattle
# footsteps of whoever pushes (no voices anywhere in this film)
for at in np.arange(36.2, 41.9, 0.52):
    n = int(0.07 * SR); u = np.linspace(0, 1, n); put(echo(bp(rng.standard_normal(n), 250, 1600) * np.exp(-u * 10), ((0.045, 0.4), (0.09, 0.2)), 0.2), at, -0.35, 0.035)
# the PA chime: two struck tones, falling, heard down a hard corridor
def chime(f, d=1.5):
    n = int(d * SR); u = np.arange(n) / SR
    x = sum(a_ * np.sin(2 * np.pi * f * h * u) * np.exp(-u * (2.6 + 1.4 * h)) for h, a_ in ((1, 1.0), (2.0, 0.35), (3.01, 0.18), (4.2, 0.07))) * ss(0, 0.004, u)
    return echo(x, ((0.083, 0.45), (0.171, 0.30), (0.262, 0.18), (0.39, 0.10)), 0.6)
put(chime(659.3), T_HOSP + 0.55, -0.25, 0.085); put(chime(523.3), T_HOSP + 1.15, -0.25, 0.085)
# the emergency doorway: the air changes as the header passes overhead, and behind the gurney the leaves swing shut
TD = T_HOSP + (10.5 - 3.2) / 2.5
n = int(0.9 * SR); u = np.linspace(-1, 1, n); put(bp(rng.standard_normal(n), 300, 1800) * np.exp(-(u / 0.33) ** 2), TD - 0.45, 0.0, 0.05)
def thud(g, f0=58):
    n = int(0.7 * SR); u = np.arange(n) / SR
    x = np.sin(2 * np.pi * f0 * u * (1 - 0.25 * u)) * np.exp(-u * 11) + 0.5 * bp(rng.standard_normal(n), 150, 900) * np.exp(-u * 26) + 0.12 * bp(rng.standard_normal(n), 2200, 5000) * np.exp(-u * 60)
    return echo(x * ss(0, 0.003, u), ((0.07, 0.4), (0.15, 0.25), (0.27, 0.12)), 0.5) * g
put(thud(0.20), TD + 0.95, 0.15, 1.0); put(thud(0.11, 66), TD + 1.32, -0.1, 1.0)   # they meet, bounce once
# monitor: 960 Hz beeps, 104 a minute in the corridor (fever), carrying on over the end card and thinning out
def beep(g, d=0.11):
    n = int(d * SR); u = np.linspace(0, 1, n); e = ss(0, 0.04, u) * (1 - ss(0.9, 1, u)); return echo((np.sin(2 * np.pi * 960 * u * d) + 0.2 * np.sin(2 * np.pi * 1920 * u * d)) * e, ((0.06, 0.18), (0.13, 0.08)), 0.25) * g
bt = T_HOSP + 0.25
while bt < T_END - 0.3: put(beep(0.085), bt, 0.45, 1.0); bt += 60 / 104.0
bt = T_END                                                                # the cut to black lands on a beep
while bt < T_CAT2 - 1.2: put(beep(0.11 * (1 - 0.85 * ss(T_END, T_CAT2 - 1.0, bt))), bt, 0.0, 1.0); bt += 60 / 104.0 * (1 + 0.05 * (bt - T_END))   # thinning out before the yard returns
endtone = lp(noise(), 200) * 0.02 * (t >= T_END) * (1 - ss(T_END, T_END + 3.0, t)); L += endtone; R += np.roll(endtone, 499)

# ---------------------------------------------------------------- master
x = np.stack([L, R], 1); x = signal.sosfilt(signal.butter(2, 28, btype="high", fs=SR, output="sos"), x, axis=0)
x *= (ss(0, 0.6, t) * (1 - ss(DUR - 0.5, DUR, t)) * (1 - ss(T_PART - 0.45, T_PART - 0.03, t) * (t < T_PART)) * np.where(t >= T_PART, ss(T_PART + 0.02, T_PART + 0.12, t), 1))[:, None]   # clean tails at both ends and on both sides of the join
x = np.tanh(x * 3.2) / 3.2 * 3.0                                         # gentle limiter, then level
peak = np.abs(x).max(); x = x / peak * 0.89 if peak > 0.89 else x
wavfile.write(sys.argv[2], SR, (x * 32767).astype(np.int16)); print("audio: %.1f s, peak %.2f" % (DUR, np.abs(x).max()))
