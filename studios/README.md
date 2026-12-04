# Studios and AI Agent

`gateway/studio/*_studio.py`, `gateway/*_store.py` and `gateway/agent.py` are the AI Agent and the Ads, Marketing,
Shorts and Faceless studios. Everything else in this folder is a small adapter that connects them to this app: the
local database (`database.py`), one local user (`auth/`), file storage and the model calls (through `bridge.py` to the
API provider you picked). The folder is on `sys.path`, which is why the packages are called `gateway` and `auth`.
