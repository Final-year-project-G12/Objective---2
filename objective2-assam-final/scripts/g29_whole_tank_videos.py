"""scripts/g29_whole_tank_videos.py - mp4 videos of the Assam Fluent whole-tank discharge, in the style of the Tamil Nadu criteria videos.

Per regime: temperature | liquid fraction side by side, one frame per 2 simulated minutes (Fluent frames_a{c}_vid), a title bar with the chosen
design and a live readout (water average temperature, capsule liquid fraction) taken from a{c}_vid_discharge_timeseries.csv.
Also COMPARE_temperature / COMPARE_liquid_fraction: the three regimes side by side.
No interpolation between frames: every picture is a real Fluent export. 2-D proxy, consistency cross-check, not validation.
Output: cfd_ansys/whole_tank/videos/*.mp4   (ffmpeg from imageio_ffmpeg)
"""
import csv, json, re, subprocess, sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent.parent
W = ROOT / "cfd_ansys" / "whole_tank"; OUT = W / "videos"; OUT.mkdir(exist_ok=True)
FF = imageio_ffmpeg.get_ffmpeg_exe()
TAG = sys.argv[1] if len(sys.argv) > 1 else "vid"


def font(sz, bold=False):
    for n in (("arialbd.ttf" if bold else "arial.ttf"), "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(n, sz)
        except OSError:
            pass
    return ImageFont.load_default()


def minute(p):
    return int(re.search(r"_(\d+)", p.stem).group(1))


def design(c):
    d = json.load(open(ROOT / "results" / f"g10_selection_r{c}.json"))["chosen"]
    return f"R_in {d['R_in_m']*1000:.1f} mm, {d['N']} capsules, PCM {d['pcm_mass_kg']:.1f} kg, flow {d['flow']:.3f} kg/s, {d['arrangement']}"


def series(c):
    p = W / f"a{c}_{TAG}_discharge_timeseries.csv"
    return {int(round(float(r["minute"]))): r for r in csv.DictReader(open(p))}


def frames(c, field):
    d = W / "figures" / f"frames_a{c}_{TAG}"
    return {minute(p): p for p in d.glob(f"{field}_*.png")}


def encode(imgs, path, fps=5, hold=8):
    w, h = imgs[0].size; w -= w % 2; h -= h % 2
    cmd = [FF, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-",
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(path)]
    pr = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    seq = imgs + [imgs[-1]] * hold
    for im in seq:
        pr.stdin.write(im.convert("RGB").crop((0, 0, w, h)).tobytes())
    pr.stdin.close(); pr.wait()


def bar(w, title, sub, h=70):
    b = Image.new("RGB", (w, h), (30, 30, 38)); d = ImageDraw.Draw(b)
    d.text((14, 8), title, font=font(25, True), fill="white"); d.text((14, 42), sub, font=font(17), fill=(205, 205, 210))
    return b


def regime_video(c):
    T, L, S = frames(c, "temp"), frames(c, "liqfrac"), series(c)
    mins = sorted(set(T) & set(L)); imgs = []
    for m in mins:
        a, b = Image.open(T[m]).convert("RGB"), Image.open(L[m]).convert("RGB")
        w = a.width + b.width; r = S.get(m, {})
        sub = (f"Fluent 2-D tank discharge, capsules start melted at 70 C in 30 C water, no sun   |   t = {m} min   |   "
               f"water avg {float(r['water_avg_C']):.1f} C, capsule liquid fraction {float(r['liquid_fraction']):.2f}") if r else f"t = {m} min"
        im = Image.new("RGB", (w, a.height + 70), "white"); im.paste(bar(w, f"Assam regime {c}  |  {design(c)}", sub), (0, 0)); im.paste(a, (0, 70)); im.paste(b, (a.width, 70))
        imgs.append(im)
    p = OUT / f"assam_regime{c}_discharge.mp4"; encode(imgs, p); print(p.name, len(imgs), "frames")


def compare_video(field, label):
    F = {c: frames(c, field) for c in (0, 1, 2)}; S = {c: series(c) for c in (0, 1, 2)}
    mins = sorted(set(F[0]) & set(F[1]) & set(F[2])); imgs = []
    for m in mins:
        ims = [Image.open(F[c][m]).convert("RGB") for c in (0, 1, 2)]
        w0, h0 = ims[0].size; sc = 0.66; tw, th = int(w0 * sc), int(h0 * sc)
        ims = [i.resize((tw, th), Image.LANCZOS) for i in ims]
        im = Image.new("RGB", (tw * 3, th + 70 + 34), "white")
        im.paste(bar(tw * 3, f"Assam, three regimes side by side: {label}", f"t = {m} min after the sun goes off   |   same Fluent set-up for all three; only the chosen design differs (2-D slice, cross-check)"), (0, 0))
        for k, c in enumerate((0, 1, 2)):
            d = ImageDraw.Draw(im); x = k * tw
            d.rectangle((x, 70, x + tw, 104), fill=(232, 232, 236))
            r = S[c].get(m, {}); tx = f"regime {c}  |  water {float(r['water_avg_C']):.1f} C, liquid {float(r['liquid_fraction']):.2f}" if r else f"regime {c}"
            d.text((x + 8, 77), tx, font=font(17, True), fill="black"); im.paste(ims[k], (x, 104))
        imgs.append(im)
    p = OUT / f"COMPARE_{label.replace(' ', '_')}_assam_regimes.mp4"; encode(imgs, p); print(p.name, len(imgs), "frames")


if __name__ == "__main__":
    for c in (0, 1, 2):
        regime_video(c)
    compare_video("temp", "temperature"); compare_video("liqfrac", "liquid fraction")
