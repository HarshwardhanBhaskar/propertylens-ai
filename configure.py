from getpass import getpass
from pathlib import Path
from dotenv import set_key

path=Path(__file__).resolve().with_name(".env")
for key in ("APISH_KEY","OPENROUTER_API_KEY"):
    value=getpass(f"{key} (Enter to keep unchanged): ").strip()
    if value:
        set_key(str(path),key,value)
print("Configuration saved. Restart PropertyLens to load changes.")
