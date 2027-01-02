"""Single installation module catalogue and dependency resolver."""
import json
from pathlib import Path
import sys

MODULES = json.loads(Path(__file__).with_name("catalog.json").read_text())
PRESETS = {
    "minimal": ["base"],
    "headless": ["base", "gps", "radio", "sensors", "arduino", "power", "network", "collector"],
    "desktop": ["desktop", "fonts", "neovim"],
    "simplydeck": ["desktop", "fonts", "neovim", "browser", "development", "gps", "radio", "sensors", "arduino", "power", "network", "collector"],
    "full": [x for x in MODULES if x not in {"autostart", "security", "firewall", "maps", "bluetooth", "meshtastic", "power_profiles", "display_tools", "field_tools"}],
}

def resolve(names):
    seen = set()
    def add(name):
        if name not in MODULES:
            raise ValueError(f"Unknown module: {name}")
        if name in seen:
            return
        for dep in MODULES[name]["requires"]:
            add(dep)
        seen.add(name)
    add("base")
    for name in names:
        add(name)
    return [name for name in MODULES if name in seen]

def packages(names):
    return list(dict.fromkeys(p for n in resolve(names) for p in MODULES[n]["packages"]))

if __name__ == "__main__":
    try:
        if sys.argv[1] == "resolve":
            print("\n".join(resolve(sys.argv[2:])))
        elif sys.argv[1] == "packages":
            print("\n".join(packages(sys.argv[2:])))
        else:
            raise ValueError("Unknown command")
    except (ValueError, IndexError) as e:
        sys.exit(str(e))
