# goes into oc.exe as __main__.py: runs app\oc.py of the same installation
import os
import runpy
import sys
base = os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[0])))
runpy.run_path(os.path.join(base, "app", "oc.py"), run_name="__main__")
