"""Write the registry config of the real dashboard config for the node tests: python3 -P -m dashboard.tests.registry_json build/registry.json."""

import json
import sys
from pathlib import Path

from dashboard.boot import registry_config
from dashboard.tests.support import expanded_config

out = Path(sys.argv[1])
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(
    json.dumps({k: v for k, v in registry_config(expanded_config()).items() if k != "words"}), encoding="utf-8"
)
