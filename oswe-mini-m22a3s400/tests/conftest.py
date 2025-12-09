import os
import sys

# Ensure `src` package can be imported when tests run from workspace root.
HERE = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
