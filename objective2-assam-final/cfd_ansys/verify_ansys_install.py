"""Verify the ANSYS Fluent Student install by launching a headless 2D double-precision session and exiting."""
import os, sys, time
os.environ.setdefault("AWP_ROOT261", r"C:\Program Files\ANSYS Inc\ANSYS Student\v261")
import ansys.fluent.core as pyfluent
t = time.time()
s = pyfluent.launch_fluent(mode="solver", dimension=pyfluent.Dimension.TWO, precision=pyfluent.Precision.DOUBLE,
                           processor_count=1, ui_mode="no_gui", cleanup_on_exit=True, cwd=r"C:\fluent_work" if os.path.isdir(r"C:\fluent_work") else None)
print("LAUNCHED in %.0fs" % (time.time() - t))
try:
    print("Fluent version:", s.get_fluent_version())
except Exception as e:
    print("version query failed:", e)
s.exit()
print("EXITED CLEAN")
