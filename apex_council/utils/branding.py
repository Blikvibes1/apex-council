"""Firm branding for reports."""
import os
from pathlib import Path
from typing import Dict, Any

BRAND_PATH = Path("data/branding.json")


def default_brand() -> Dict[str, Any]:
    return {
        "firm_name": os.getenv("FIRM_NAME", "Apex Council"),
        "tagline": os.getenv("FIRM_TAGLINE", "Clear answers from a team of specialists"),
        "footer": os.getenv("FIRM_FOOTER", "Confidential — prepared for the client"),
        "primary_color": os.getenv("FIRM_COLOR", "#5b9fd4"),
        "logo_text": os.getenv("FIRM_LOGO_TEXT", "AC"),
    }


def load_brand() -> Dict[str, Any]:
    if BRAND_PATH.exists():
        try:
            import json
            data = json.loads(BRAND_PATH.read_text())
            base = default_brand()
            base.update({k: v for k, v in data.items() if v})
            return base
        except Exception:
            pass
    return default_brand()


def save_brand(data: Dict[str, Any]) -> Dict[str, Any]:
    import json
    BRAND_PATH.parent.mkdir(parents=True, exist_ok=True)
    cur = load_brand()
    cur.update(data)
    BRAND_PATH.write_text(json.dumps(cur, indent=2))
    return cur
