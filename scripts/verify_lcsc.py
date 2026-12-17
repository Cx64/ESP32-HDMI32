import json
import urllib.request
import easyeda2kicad.easyeda.easyeda_api as ee_api
from easyeda2kicad.easyeda.easyeda_api import EasyedaApi

ee_api.API_ENDPOINT = "https://lceda.cn/api/products/{lcsc_id}/components"
ee_api.ENDPOINT_SVG = "https://lceda.cn/api/products/{lcsc_id}/svgs"

CANDIDATES = [
    "C2973667",
    "C2914316",
    "C165948",
    "C968586",
    "C111196",
    "C585350",
    "C138388",
    "C5151728",
    "C382144",
    "C840786",
    "C70285",
    "C41361564",
    "C54422107",
    "C49329913",
    "C6089346",
    "C6089354",
]

api = EasyedaApi(use_cache=False)
api.headers["Referer"] = "https://lceda.cn/"

print("=== LCSC / LCEDA Component Verification ===")
for cid in CANDIDATES:
    try:
        res = api.get_cad_data_of_component(cid)
        if not res:
            print(f"{cid}: NO RESULT")
            continue
        title = res.get("title", "")
        c_para = res.get("dataStr", {}).get("head", {}).get("c_para", {})
        pkg = c_para.get("package", "")
        mfr_part = c_para.get("Manufacturer Part", "")
        mfr = c_para.get("Manufacturer", "")
        has_sym = bool(res.get("dataStr", {}).get("shape"))
        pkg_detail = res.get("packageDetail") or {}
        has_fp = bool(pkg_detail.get("dataStr", {}).get("shape"))
        has_3d = any(
            isinstance(s, str) and s.startswith("SVGNODE~")
            for s in pkg_detail.get("dataStr", {}).get("shape", [])
        )
        # Check JLCPCB stock/type
        jlc = api.search_jlcpcb_components(cid, page=1, page_size=3)
        jlc_match = next((r for r in jlc.get("results", []) if r.get("lcsc") == cid), None)
        jlc_str = (
            f"type={jlc_match['type']} stock={jlc_match['stock']} desc={jlc_match['description']!r}"
            if jlc_match
            else "jlc=not_found"
        )
        print(
            f"{cid}: title={title!r} | mfr={mfr!r} | mpn={mfr_part!r} | pkg={pkg!r} | sym={has_sym} fp={has_fp} 3d={has_3d} | {jlc_str}"
        )
    except Exception as e:
        print(f"{cid}: ERROR {e}")

print("\n=== Search JLCPCB 24.576MHz 3225 crystal & ESD0524P & MicroSD push-push ===")
for kw in ["24.576MHz 3225", "ESD0524P", "HDMI-A-19", "MicroSD push"]:
    res = api.search_jlcpcb_components(kw, page=1, page_size=6)
    print(f"Search {kw!r} (total={res.get('total')}):")
    for r in res.get("results", []):
        print(f"  {r['lcsc']}: {r['model']!r} pkg={r['package']!r} type={r['type']} stock={r['stock']} desc={r['description']!r}")
