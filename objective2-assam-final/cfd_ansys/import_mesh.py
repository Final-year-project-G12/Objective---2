"""Import a gmsh CGNS capsule mesh into Fluent (2D double precision) and write a mesh-only case file.
Usage: python import_mesh.py <mesh.cgns> <out_case_basename>   (case written to %FLUENT_WORK%, default C:\fluent_work)"""
import os, sys
os.environ.setdefault("AWP_ROOT261", r"C:\Program Files\ANSYS Inc\ANSYS Student\v261")
import ansys.fluent.core as pyfluent
mesh, base = os.path.abspath(sys.argv[1]), sys.argv[2]
work = os.environ.get("FLUENT_WORK", r"C:\fluent_work"); os.makedirs(work, exist_ok=True)
s = pyfluent.launch_fluent(mode="solver", dimension=2, precision="double", processor_count=1, ui_mode="no_gui_or_graphics",
                           start_timeout=300, cwd=work)
try:
    s.tui.file.import_.cgns.mesh(mesh.replace("\\", "/"))
    out = os.path.join(work, f"{base}_mesh_only.cas.h5")
    s.tui.file.write_case(out.replace("\\", "/"))
    print("WROTE", out)
finally:
    s.exit()
