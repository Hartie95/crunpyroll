<p align="center">
    <a href="https://github.com/stefanodvx/crunpyroll">
        <img src="https://github.com/stefanodvx/crunpyroll/assets/69367859/255bd391-3a7c-44f1-bf8c-08de275e73e9" alt="Crunpyroll">
    </a>
</p>

---

#### Features 🔥
- Fully async ([httpx](https://www.python-httpx.org/))
- Python 3.7+ support
- Clean and modern code
- Updated to latest Crunchyroll API

---

#### Installation ⚙️
```bash
# Using Git
pip install -U git+https://github.com/Pixel-LH/crunpyroll

# Using PyPi (Recommended)
pip install -U crunpyroll
```

---

#### Documentation 📄
The documentation page undergoes automatic updates with each push. To access the latest documentation page, kindly refer to our [Read the Docs](https://crunpyroll.readthedocs.io/) project.

---

#### Example Code ❓
```py3
import crunpyroll
import asyncio
from crunpyroll.enums import DeviceAuthState

def on_code(code, state):
    if state is DeviceAuthState.CODE_READY:
        print(f"Open {code.verification_uri} and enter {code.user_code}")

client = crunpyroll.Client(
    on_tokens_changed=lambda tokens: tokens.save("tokens.json"),
    locale="it-IT"
)
async def main():
    # Start client and login with a device code
    await client.start(device_code_callback=on_code)
    # Search for Attack on Titan
    query = await client.search("Attack On Titan")
    series_id = query.items[0].id
    print(series_id)
    # Retrieve all seasons of the series
    seasons = await client.get_seasons(series_id)
    print(seasons)

asyncio.run(main())
```

---

#### Device code login & storing the session 🔐
Log in with an activation code. The callback gets the code and a state, so you can show it in a UI or print it in a CI log.
```py3
import asyncio
import os
import crunpyroll
from crunpyroll.enums import DeviceAuthState
from crunpyroll.types import SessionTokens

TOKEN_FILE = "tokens.json"

def on_code(code, state):  # sync or async
    if state is DeviceAuthState.CODE_READY:
        print(f"Open {code.verification_uri} and enter {code.user_code}")
    elif state is DeviceAuthState.SUCCESS:
        print("Logged in")

client = crunpyroll.Client(
    # restore the previous session, if there is one
    tokens=SessionTokens.load(TOKEN_FILE) if os.path.exists(TOKEN_FILE) else None,
    # called after the login and after every token refresh
    on_tokens_changed=lambda tokens: tokens.save(TOKEN_FILE),
)

async def main():
    # uses the stored tokens, falls back to the device code login
    await client.start(device_code_callback=on_code)
    print(await client.get_profile())

asyncio.run(main())
```
`client.tokens` returns the current `SessionTokens` (`to_dict()`/`from_dict()` for your own storage). Tokens work like a password, keep them private.

---

#### Downloading content 🔑
Crunchyroll has recently implemented the Widevine and PlayReady **Digital Rights Management (DRM)** systems, which has led to challenges for certain users attempting to download content from the platform.

Subsequently, the following code provides an illustrative example of obtaining decryption keys through the utilities of the [pywidevine](https://github.com/devine-dl/pywidevine) library and an L3 Content Decryption Module (CDM).
```py3
from pywidevine.cdm import Cdm
from pywidevine.pssh import PSSH
from pywidevine.device import Device
...
device = Device.load("l3cdm.wvd")
cdm = Cdm.from_device(device)
# Get streams of the episode/movie
streams = await client.get_streams("GRVDQ1G4R")
# Get manifest of the format you prefer
manifest = await client.get_manifest(streams.hardsubs[0].url)
# print(manifest)
# Get Widevine PSSH from manifest
pssh = PSSH(manifest.content_protection.widevine.pssh)
session_id = cdm.open()
challenge = cdm.get_license_challenge(session_id, pssh)
license = await client.get_license(
    streams.media_id,
    challenge=challenge,
    token=streams.token
)
cdm.parse_license(session_id, license)
for key in cdm.get_keys(session_id, "CONTENT"):
    print(f"{key.kid.hex}:{key.key.hex()}")
cdm.close(session_id)
# Deleting active streams will prevent Crunchyroll HTTP 420 (too_many_queued_streams) error.
await client.delete_active_stream(
    streams.media_id,
    token=streams.token
)
```
Output:
```bash
056ec1ca849e350181753cacc9bd404b:2307a188ecd8de3859b71b30791f171d
```
> [!TIP]
> Decryption keys are universally applicable to both video and audio streams, maintaining consistency across all available formats.
