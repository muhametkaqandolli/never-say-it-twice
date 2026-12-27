"""Entry point: python3 -I path/to/nsit/__main__.py <command> ...   (or: ... hook <Event>)

Run with -I (isolated mode) so nothing in the project folder or PYTHONPATH can shadow a module.
"""

import os
import sys

if sys.version_info < (3, 8):
    sys.exit("never-say-it-twice needs Python 3.8 or newer")  # nsit-hook then tries the next Python

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if __name__ == "__main__":
    if sys.argv[1:2] == ["hook"]:
        # Never fail here: nsit-hook reads any other exit code as a Python that can't run the plugin.
        try:
            from nsit.hooks import main as hook_main
            hook_main(sys.argv[2:])
        except Exception as e:
            print("never-say-it-twice: the hook failed: %s: %s" % (type(e).__name__, e), file=sys.stderr)
        sys.exit(0)
    from nsit.cli import main
    sys.exit(main())
