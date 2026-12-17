from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

for site_packages in sorted((ROOT / ".venv").glob("lib/python*/site-packages")):
    sys.path.insert(0, str(site_packages))
windows_site_packages = ROOT / ".venv" / "Lib" / "site-packages"
if windows_site_packages.exists():
    sys.path.insert(0, str(windows_site_packages))

from e015_netia.cli import main


if __name__ == "__main__":
    raise SystemExit(main())
