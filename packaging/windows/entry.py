"""Point d'entrée du binaire PyInstaller (imports absolus uniquement)."""

import sys

from agora.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
