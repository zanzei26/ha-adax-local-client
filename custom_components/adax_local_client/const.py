"""Konstanter for Adax Local Client."""

from __future__ import annotations

DOMAIN = "adax_local_client"

CONF_HOST = "host"
CONF_PASSWORD = "password"
CONF_NAME = "name"
CONF_HEATERS = "heaters"
# Stabil id per ovn (Adax-ens heater-id). Eldre oppføringer mangler den og bruker
# opprinnelig IP som id, slik at unique_id ikke endres når ovnen får ny IP.
CONF_UID = "uid"

# Adax intern sky-backend (brukt bare ved oppsett for å hente localPassword).
CLOUD_BASE = "https://smart-apps-1.adax.no/sheater-client-api"
CLOUD_OAUTH_GOOGLE = CLOUD_BASE + "/oauth?type=google&timeZone=60&localeName=en&app=adax"

DEFAULT_SCAN_INTERVAL = 60  # sekunder
MIN_TEMP = 5.0
MAX_TEMP = 35.0
