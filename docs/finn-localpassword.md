# Hente ut localPassword per ovn

`localPassword` er en tilfeldig hemmelighet Adax setter ved registrering. Den finnes
bare i Adax-skyen (ikke i appen sine innstillinger, ikke i det offisielle API-et, og
firmware 2.0.x sender den bare som hash lokalt – så den kan ikke avlyttes).

Slik hentes den ut (krever din egen Adax-innlogging):

1. **Logg inn** på Adax-kontoen og få en `loginId` + `privateKey`:
   - E-post/passord: `POST https://smart-apps-1.adax.no/sheater-client-api/rest/users/login/id`
     med form `login`, `password`, `appVersion`, `device`, `os`, `timeOffset`, `timeZone`, `locale`.
   - Google: åpne i nettleser
     `https://smart-apps-1.adax.no/sheater-client-api/oauth?type=google&timeZone=60&localeName=en&app=adax`,
     fullfør Google-innloggingen, og les JSON-svaret fra retur-URL-en `.../rest/users/google/id`.
   - Svaret har `id` (loginId) og `privateKey` (DSA-nøkkel, hex med kolon = PKCS8 DER).
2. **Hent ovnene** med et signert kall:
   - `POST https://smart-apps-1.adax.no/sheater-client-api/rest/heaters/list/2/<loginId>`
     med form-felt `signature` = hex( **SHA1withDSA**-signatur over `BE8(2) + BE8(loginId)` ),
     signert med `privateKey`.
   - Svaret er `HeaterInfo[]` der hver ovn har `name`, `id`, `ip` og **`localPassword`**.

Eksempel (Python):

```python
import struct, binascii, urllib.request, urllib.parse, json
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.serialization import load_der_private_key

login_id = 123456
private_key_hex = "30:82:...".replace(":", "")
key = load_der_private_key(binascii.unhexlify(private_key_hex), password=None)
sig = binascii.hexlify(
    key.sign(struct.pack(">q", 2) + struct.pack(">q", login_id), hashes.SHA1())
).decode()
data = urllib.parse.urlencode({"signature": sig}).encode()
url = f"https://smart-apps-1.adax.no/sheater-client-api/rest/heaters/list/2/{login_id}"
req = urllib.request.Request(
    url, data=data, method="POST", headers={"Content-Type": "application/x-www-form-urlencoded"}
)
print(json.loads(urllib.request.urlopen(req, timeout=25).read())[1])
```

`smart-apps-1.adax.no` bruker vanlig TLS (ingen cert-pinning).
