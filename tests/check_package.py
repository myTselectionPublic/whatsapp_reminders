"""Validate the standalone HACS package from a clean checkout."""

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = ROOT / "custom_components"
DOMAIN = "whatsapp_reminders"
PACKAGE = COMPONENTS / DOMAIN


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    assert [p.name for p in COMPONENTS.iterdir() if p.is_dir()] == [DOMAIN]
    hacs = load(ROOT / "hacs.json")
    manifest = load(PACKAGE / "manifest.json")
    assert manifest["domain"] == DOMAIN
    assert manifest["name"] == hacs["name"]
    assert manifest["documentation"].startswith("https://github.com/")
    assert manifest["issue_tracker"] == manifest["documentation"] + "/issues"
    assert manifest["codeowners"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"])
    if len(sys.argv) > 1 and sys.argv[1] != manifest["version"]:
        raise SystemExit("The release tag must equal the integration version.")
    assert (PACKAGE / "brand/icon.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert load(PACKAGE / "strings.json") == load(PACKAGE / "translations/en.json")
    for name in (
        "__init__",
        "config_flow",
        "gateway",
        "manager",
        "summary",
        "volume",
        "sensor",
        "binary_sensor",
        "switch",
        "entity",
    ):
        path = PACKAGE / f"{name}.py"
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    print(f"Validated {DOMAIN} {manifest['version']}")


if __name__ == "__main__":
    main()
