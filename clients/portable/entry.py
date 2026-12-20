"""The one-file Freefall: everything in a single exe, nothing to install.

Built by .github/workflows/portable.yml in the private panel repository, which
is the only place the model key exists. The bundle carries the brain (Python,
frozen), the Windows client (Rust) and the key, so double-clicking the exe is
the whole setup.
"""

import sys

from freefall.portable import main

if __name__ == "__main__":
    sys.exit(main())
