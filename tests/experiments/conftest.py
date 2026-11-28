"""Lab tests import the lab modules directly (experiments/ is not a package)."""

import sys

from oc_fastmcp.lib.paths import find_repo_root

LAB_DIRS = [find_repo_root() / "experiments" / "05_discovery"]

for lab in LAB_DIRS:
    if str(lab) not in sys.path:
        sys.path.insert(0, str(lab))
