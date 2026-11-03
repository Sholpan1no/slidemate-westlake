#!/usr/bin/env python3
"""Source-checkout entry point. Installed environments can use `slidemate`."""
import _bootstrap
from slidemate.cli import main

if __name__ == '__main__':
    raise SystemExit(main())
