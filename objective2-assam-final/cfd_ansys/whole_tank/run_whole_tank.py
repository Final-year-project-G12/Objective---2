"""
cfd_ansys/whole_tank/run_whole_tank.py - Assam whole-tank discharge in ANSYS Fluent (2-D planar proxy), one regime per run.

Adapted from the Tamil Nadu whole-tank discharge study (objective2-tamilnadu/ansys/criteria_0_optimal_reference/fluent_tank_discharge_criteria.py; that repository is only read,
never changed). Same idea: all capsules start HOT and fully melted, tank water starts COLD, no sun, sealed insulated tank (adiabatic walls) -> the capsules SOLIDIFY and give
their heat to the water. What differs: the design comes from the Assam O2 selection record (results/g10_selection_r<regime>.json), the PCM is savE OM46 with the Assam
single-capsule CFD properties (cfd_ansys/cases/pcm_savE_OM46.json, solidus = Tm, liquidus = solidus + 2 K), the collector is 2.0 m2, and the mesh resolution is a command-line choice.

2-D PROXY (rule carried over from the Tamil Nadu study, stated here so nothing is hidden): the planar slice draws round(N_3d * 34 / 104) capsules of inner radius 0.5 * R_in_3d.
It shows structure, temperature fields and melt-front shape. It is NOT validation, and kWh numbers come from the node model, not from this slice (plan rule R17, section 6).

Usage (from the project root, one Fluent session at a time - Student licence):
  python cfd_ansys/whole_tank/run_whole_tank.py 0 --hours 2 --dt 60 --nx 360 --ny 640
  python cfd_ansys/whole_tank/run_whole_tank.py 0 --hours 0.05 --dt 60 --nx 180 --ny 320 --tag smoke      # quick timing test
"""
import argparse, csv, json, os, sys, time, traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from make_system_mesh import write_system_msh          # noqa: E402

os.environ.setdefault("AWP_ROOT261", r"C:\Program Files\ANSYS Inc\ANSYS Student\v261")
import ansys.fluent.core as pyfluent                    # noqa: E402

WORK = Path(r"C:\fluent_work")
T_WATER_COLD, T_CAPSULE_HOT = 303.15, 343.15            # 30 C cold water, 70 C melted capsules
MUSHY_K = 2.0                                            # liquidus = solidus + 2 K (same as the Assam single-capsule case)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("regime", type=int)
    ap.add_argument("--hours", type=float, default=2.0)
    ap.add_argument("--dt", type=float, default=60.0)
    ap.add_argument("--nx", type=int, default=360)
    ap.add_argument("--ny", type=int, default=640)
    ap.add_argument("--tag", default="")
    ap.add_argument("--print-every", type=float, default=10.0)
    ap.add_argument("--frame-every", type=float, default=10.0)
    ap.add_argument("--spec", default=None, help="L8 criteria spec json (cfd_ansys/whole_tank/specs/crit<k>.json); default: the regime's chosen design")
    args = ap.parse_args()
    c = args.regime
    tag = f"a{c}{('_' + args.tag) if args.tag else ''}"
    out = HERE / "figures"; out.mkdir(exist_ok=True)
    frames = out / f"frames_{tag}"; frames.mkdir(exist_ok=True)
    mesh = HERE / "mesh" / f"tank_{tag}.msh"
    if args.spec:
        sel = json.loads(Path(args.spec).read_text(encoding="utf-8"))
        p = json.loads((ROOT / sel["pcm_card"]).read_text(encoding="utf-8"))
    else:
        sel = json.loads((ROOT / f"results/g10_selection_r{c}.json").read_text(encoding="utf-8"))["chosen"]
        p = json.loads((ROOT / "cfd_ansys/cases/l8_n_Tricosane.json").read_text(encoding="utf-8"))   # node-model card of the chosen PCM
    n3d, r3d = int(sel["N"]), float(sel["R_in_m"])
    drawn, r2d = round(n3d * 34 / 104), 0.5 * r3d
    info = write_system_msh(mesh, volume_L=100.0, collector_area_m2=2.0, r_in_m=r2d, n_capsules=drawn, fraction=0.15, arrangement=sel["arrangement"], nx=args.nx, ny=args.ny)
    cell_area = (info["domain_W_m"] / args.nx) * (info["domain_H_m"] / args.ny)
    a_water, a_pcm = info["cell_zones"]["water"] * cell_area, info["cell_zones"].get("pcm", 0) * cell_area
    n_steps = int(round(args.hours * 3600 / args.dt))
    print(f"=== ASSAM WHOLE-TANK DISCHARGE regime {c} ({sel['pcm']}, {sel['arrangement']}) ===", flush=True)
    print(f"  3-D design: R_in {r3d*1000:.1f} mm, {n3d} capsules, fraction {100*sel['fraction']:.1f} %; drawn here {info['n_capsules_drawn']} capsules of inner R {r2d*1000:.1f} mm (2-D proxy), "
          f"mesh {info['n_cells']} cells ({args.nx} x {args.ny})", flush=True)
    print(f"  run {args.dt:.0f} s x {n_steps} = {args.hours} h physical; PCM Tm(solidus) {p['tm_k']-273.15:.1f} C, k {p['k']}, L {p['latent']/1000:.0f} kJ/kg", flush=True)

    solver = pyfluent.launch_fluent(product_version="26.1.0", dimension=2, precision="double", processor_count=2, ui_mode="no_gui", start_timeout=300, cwd=str(WORK), start_watchdog=False)
    print("LAUNCH OK", flush=True)

    def step(label, fn):
        try:
            fn(); print(f"  ok: {label}", flush=True)
        except Exception as e:
            print(f"  FAILED {label}: {type(e).__name__}: {e}", flush=True); traceback.print_exc()

    step("read mesh", lambda: solver.settings.file.read_mesh(file_name=str(mesh)))
    step("planar", lambda: setattr(solver.setup.general.solver, "two_dim_space", "planar"))
    step("energy on", lambda: setattr(solver.setup.models.energy, "enabled", True))
    step("laminar", lambda: setattr(solver.setup.models.viscous, "model", "laminar"))
    step("solidification-melting on", lambda: solver.tui.define.models.solidification_melting("yes"))

    def make_pcm():
        solver.setup.materials.fluid.create(p["name"])
        m = solver.setup.materials.fluid[p["name"]]
        m.density.option = "constant"; m.density.value = p["density"]
        m.specific_heat.option = "constant"; m.specific_heat.value = p["cp"]
        m.thermal_conductivity.option = "constant"; m.thermal_conductivity.value = p["k"]
        m.melting_heat.option = "constant"; m.melting_heat.value = p["latent"]
        m.tsolidus.option = "constant"; m.tsolidus.value = p["tm_k"]
        m.tliqidus.option = "constant"; m.tliqidus.value = p["tm_k"] + MUSHY_K
    step("create PCM material", make_pcm)

    def make_water():
        solver.setup.materials.database.copy_materials(type="fluid", form=False, names=["water-liquid"])
        w = solver.setup.materials.fluid["water-liquid"]
        w.density.value = 985.0; w.specific_heat.value = 4186.0; w.thermal_conductivity.value = 0.63; w.viscosity.value = 5.0e-4
    step("water material", make_water)
    step("aluminium material", lambda: solver.setup.materials.database.copy_materials(type="solid", form=False, names=["aluminum"]))

    def assign():
        fz, sz = solver.setup.cell_zone_conditions.fluid, solver.setup.cell_zone_conditions.solid
        for z in ("water", "panel", "riser"):
            fz[z].general.material = "water-liquid"
        fz["pcm"].general.material = p["name"]
        for z in ("shell", "absorber"):
            sz[z].general.material = "aluminum"
    step("assign zone materials", assign)

    def walls():
        w = solver.setup.boundary_conditions.wall
        for name in ("wall_absorber_ext", "wall_water_ext", "wall_riser_ext", "wall_panel_ext"):
            try:
                w[name].thermal.thermal_condition = "Heat Flux"; w[name].thermal.heat_flux.value = 0.0
            except Exception as e:
                print(f"    (wall {name}: {type(e).__name__})", flush=True)
    step("adiabatic external walls (no solar)", walls)

    def freeze_flow():
        eq = solver.settings.solution.controls.equations
        for key in ("flow", "Flow"):
            if key in eq:
                eq[key] = False; return
    step("freeze flow (energy-only, as in the Tamil Nadu study)", freeze_flow)
    step("initialize cold", lambda: (setattr(solver.solution.initialization, "initialization_type", "standard"),
                                     solver.tui.solve.initialize.set_defaults("temperature", str(T_WATER_COLD)), solver.solution.initialization.standard_initialize()))
    step("patch capsules hot", lambda: solver.tui.solve.patch("pcm", "()", "temperature", str(T_CAPSULE_HOT)))

    def zone_stat(field, zone, kind="average"):
        r = solver.solution.report_definitions
        nm = f"s_{kind}_{field.replace('-', '_')}_{zone}"
        try:
            r.volume[nm] = {"report_type": f"volume-{kind}", "field": field, "cell_zones": [zone]}
        except Exception:
            pass
        return float(list(r.compute(report_defs=[nm])[0].values())[0][0])

    t_cap0, t_wat0, lf0 = zone_stat("temperature", "pcm"), zone_stat("temperature", "water"), zone_stat("liquid-fraction", "pcm")
    print(f"  start: capsules {t_cap0-273.15:.2f} C, water {t_wat0-273.15:.2f} C, liquid fraction {lf0:.3f}", flush=True)
    if t_cap0 < T_CAPSULE_HOT - 3:
        solver.exit(); raise SystemExit("capsule patch did not take")

    g = solver.settings.results.graphics
    try:
        g.picture.use_window_resolution = False; g.picture.x_resolution = 1500; g.picture.y_resolution = 1100
    except Exception:
        pass

    def save(field, fname, fixed_range):
        try:
            name = f"tc_{field.replace('-', '_')}"
            if name not in g.contour:
                g.contour.create(name)
            cc = g.contour[name]; cc.field = field; cc.surfaces_list = []; cc.filled = True; cc.node_values = True
            cc.range_option.option = "auto-range-off"; cc.range_option.auto_range_off.minimum, cc.range_option.auto_range_off.maximum = fixed_range
            cc.display(); g.picture.save_picture(file_name=str(fname))
            print(f"  saved {Path(fname).name}: {'OK' if Path(fname).exists() else 'EMPTY'}", flush=True)
        except Exception as e:
            print(f"  (save {Path(fname).name}: {type(e).__name__}: {e})", flush=True)

    def both(label, folder, prefix):
        save("temperature", folder / f"{prefix}temp_{label}.png", (T_WATER_COLD, T_CAPSULE_HOT))
        save("liquid-fraction", folder / f"{prefix}liqfrac_{label}.png", (0.0, 1.0))
    both("START", out, f"{tag}_")

    step("transient", lambda: setattr(solver.setup.general.solver, "time", "unsteady-1st-order"))
    rc = solver.solution.run_calculation
    rc.parameters.time_step_size = args.dt
    rc.parameters.max_iter_per_time_step = 30
    spm = max(1, round(60 / args.dt))
    csv_path = HERE / f"{tag}_discharge_timeseries.csv"
    fh = open(csv_path, "w", newline=""); wr = csv.writer(fh)
    wr.writerow(["minute", "water_avg_C", "water_max_C", "pcm_avg_C", "pcm_min_C", "liquid_fraction", "heat_to_water_kJ_per_m"]); wr.writerow([0, t_wat0 - 273.15, t_wat0 - 273.15, t_cap0 - 273.15, t_cap0 - 273.15, lf0, 0.0])
    rho_w, cp_w, t0w = 985.0, 4186.0, time.time(),
    done, mid_saved = 0, False
    while done < n_steps:
        n = min(spm, n_steps - done)
        rc.parameters.time_step_count = n; rc.calculate(); done += n
        minute = done * args.dt / 60.0
        tw, twmx = zone_stat("temperature", "water"), zone_stat("temperature", "water", "max")
        tc, tcmn, lf = zone_stat("temperature", "pcm"), zone_stat("temperature", "pcm", "min"), zone_stat("liquid-fraction", "pcm")
        q_w = rho_w * cp_w * a_water * (tw - t_wat0) / 1000.0
        wr.writerow([f"{minute:.2f}", f"{tw-273.15:.3f}", f"{twmx-273.15:.3f}", f"{tc-273.15:.3f}", f"{tcmn-273.15:.3f}", f"{lf:.4f}", f"{q_w:.2f}"]); fh.flush()
        if int(round(minute)) % max(1, int(round(args.print_every))) == 0 or done >= n_steps:
            print(f"  t={minute:6.1f} min | water {tw-273.15:6.2f} C (max {twmx-273.15:6.2f}) | PCM {tc-273.15:6.2f} C (min {tcmn-273.15:6.2f}) | liquid fraction {lf:.3f} | heat->water {q_w:8.1f} kJ/m | wall {time.time()-t0w:5.0f} s", flush=True)
        if not mid_saved and done >= n_steps // 2:
            both("MID", out, f"{tag}_"); mid_saved = True
        if int(round(minute)) % max(1, int(round(args.frame_every))) == 0:
            both(f"{int(round(minute)):04d}", frames, "")
    fh.close()
    both("END", out, f"{tag}_")
    print(f"  RESULT regime {c}: water {t_wat0-273.15:.2f} -> {tw-273.15:.2f} C; capsules liquid fraction {lf0:.3f} -> {lf:.3f}; heat to water {q_w:.0f} kJ per metre of depth", flush=True)
    solver.exit(); print("DONE", flush=True)


if __name__ == "__main__":
    main()
