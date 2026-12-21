"""Write the OpenAPI document to a file, so the web app can generate its types without
running the server.

    uv run python -m careerpilot.scripts.export_openapi ../web/openapi.json
"""

import json
import sys
from pathlib import Path

from careerpilot.main import create_app


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("openapi.json")
    schema = create_app().openapi()
    target.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
