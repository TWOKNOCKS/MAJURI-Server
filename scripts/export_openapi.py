"""Generate the pinned API contract without starting a server or creating a DB."""
import json
from pathlib import Path
from app.main import create_app
from app.config import Settings
spec=create_app(Settings(environment="development")).openapi()
path=Path("docs/openapi.json")
path.write_text(json.dumps(spec,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(f"{path}: {len(spec['paths'])} paths, {sum(len(methods) for methods in spec['paths'].values())} operations")
