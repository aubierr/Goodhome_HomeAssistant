"""Affiche les versions Bluetooth prévues par le Home Assistant installé.

Le kit de test ne les fixe pas toutes : pip prend les plus récentes, parfois incompatibles.
"""

import json
from importlib.resources import files

manifest = files("homeassistant") / "components/bluetooth/manifest.json"
print(*json.loads(manifest.read_text(encoding="utf-8"))["requirements"], sep="\n")
