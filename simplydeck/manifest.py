"""Provider catalogue for installers, configuration tools and third-party adapters."""
import json
from .config import KINDS
from .contracts import API_VERSION, UNITS

def manifest():
    return {"api_version":API_VERSION,"capabilities":UNITS,"providers":{
        kind:{"transport":transport,"settings":{k:t.__name__ for k,t in schema.items()},
              "dependencies":deps,"capabilities":caps or "configured","commands":[]}
        for kind,(transport,schema,deps,caps) in KINDS.items()}}
if __name__=="__main__":
    print(json.dumps(manifest(),indent=2))
