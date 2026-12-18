import os
import sys
from pathlib import Path
import easyeda2kicad.easyeda.easyeda_api as ee_api
from easyeda2kicad.__main__ import main as easyeda_main

# Use EasyEDA's official CN mirror because easyeda.com returns HTTP 403 from CloudFront
ee_api.API_ENDPOINT = "https://lceda.cn/api/products/{lcsc_id}/components"
ee_api.ENDPOINT_SVG = "https://lceda.cn/api/products/{lcsc_id}/svgs"

_orig_init = ee_api.EasyedaApi.__init__


def _patched_init(self, use_cache: bool = False) -> None:
    _orig_init(self, use_cache=use_cache)
    self.headers["Referer"] = "https://lceda.cn/"


ee_api.EasyedaApi.__init__ = _patched_init

COMPONENTS = [
    ("ESP32-WROVER-E-N8R8", "C2973667"),
    ("MS9288C", "C2914316"),
    ("TYPE-C-31-M-12", "C165948"),
    ("CH340K", "C968586"),
    ("MicroSD_TF-15x15", "C111196"),
    ("HDMI-001", "C138388"),
    ("ESD0524P", "C840786"),
    ("Crystal_24.576MHz_3225", "C70568"),
    ("SW_TS-1187A", "C318884"),
    ("CH559L", "C150548"),
    ("USB-A_AF180QT1.0", "C404963"),
    ("SY6280AAC", "C55136"),
    ("USBLC6-2SC6", "C7519"),
]


def main() -> int:
    proj_dir = Path(__file__).resolve().parent.parent
    os.chdir(proj_dir)
    libs_dir = proj_dir / "libs"
    libs_dir.mkdir(parents=True, exist_ok=True)
    out_prefix = str(proj_dir / "libs" / "v1_hdmi")

    failed = []
    for label, cid in COMPONENTS:
        print(f"\n=== Importing {label} ({cid}) ===")
        rc = easyeda_main([
            "--full",
            "--project-relative",
            "--overwrite",
            "--lcsc_id",
            cid,
            "--output",
            out_prefix,
        ])
        if rc != 0:
            print(f"[WARN] --full failed for {cid}, retrying --symbol --footprint")
            rc = easyeda_main([
                "--symbol",
                "--footprint",
                "--overwrite",
                "--lcsc_id",
                cid,
                "--output",
                out_prefix,
            ])
        if rc != 0:
            failed.append((label, cid))

    if failed:
        print(f"\n[ERROR] Failed components: {failed}")
        return 1
    print(f"\nAll {len(COMPONENTS)} components imported successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
