# Adax Local Client (Home Assistant)

[![Validate](https://github.com/zanzei26/ha-adax-local-client/actions/workflows/validate.yaml/badge.svg)](https://github.com/zanzei26/ha-adax-local-client/actions/workflows/validate.yaml)
[![hacs](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)

Lokal styring av **Adax WiFi-panelovner** i Home Assistant – **uten Adax-skyen**, og
**uten å ofre Adax-appen eller Tibber-styringen**.

Den offisielle `adax`-integrasjonen har en lokal modus, men den krever Bluetooth-paring
som kobler ovnen *av* skyen (appen slutter å virke). Denne integrasjonen bruker i stedet
den *samme* lokale protokollen som Adax-appen selv (`http://<ip>/client`), så ovnene kan
styres lokalt samtidig som de fortsatt er registrert i skyen.

## Hva den gir
- `climate`-entitet per ovn med måltemperatur og live romtemperatur (lokal polling).
- All styring går rett på ovnen over LAN – ingen avhengighet av Adax sine (ustabile) skyservere.
- Ingen Bluetooth, ingen re-registrering, appen og Tibber beholdes.
- Integrasjonen snakker **bare** med ovnenes egne IP-adresser – den skanner aldri nettet.
  Gi derfor ovnene en **fast DHCP-reservasjon** i ruteren. Får en ovn likevel ny IP:
  slett integrasjonen og legg den til på nytt (henter nye adresser fra Adax-kontoen).

## Hva den *ikke* gir
- **Ingen effekt (W) eller energi (kWh).** Ovnens lokale API sier ikke om varmen står på.
  `stat`-svaret har feltene `pow` og `energ`, men de er udokumenterte og alltid `0`
  (målt på firmware 2.0.2.29). Andre lokale Adax-prosjekter har funnet det samme.
- **Ingen «varmer nå»-status** (`hvac_action`) av samme grunn – heller ukjent enn feil.
- Vil du ha forbruk per ovn: bruk en stikkontakt med strømmåling foran ovnen, eller Adax
  sin sky (som oppgir kWh per time; Adax sier ikke om tallene er målt eller beregnet).

## Oppsett – henter alt automatisk
Integrasjonen logger inn på Adax-kontoen din **én gang** for å hente hver ovns IP og
lokale passord (`localPassword`), og setter så opp alle ovnene. Kontopassordet/nøkkelen
lagres **aldri** – bare per-ovn `localPassword` (som trengs for lokal styring).

1. HACS → tre prikker → **Custom repositories** → `https://github.com/zanzei26/ha-adax-local-client`, kategori *Integration* → installer → start HA på nytt.
2. Innstillinger → Enheter og tjenester → **Legg til integrasjon** → «Adax Local Client».
3. Velg innlogging:
   - **Google:** åpne lenken som vises, logg inn, og lim inn JSON-svaret du havner på.
   - **E-post/passord:** skriv inn Adax e-post og passord (helautomatisk).
4. Alle ovnene legges til som lokale `climate`-enheter.

## Feilsøking
Innstillinger → Enheter og tjenester → Adax Local Client → ⋮ → **Last ned diagnostikk**
gir ferske, rå `info`- og `stat`-svar fra hver ovn (passord fjernet).

## Manuell installasjon
Kopier `custom_components/adax_local_client/` til `<config>/custom_components/` og start HA på nytt.

## Protokoll (kort)
```
POST http://<ip>/client?command=set_temp&value=<grader×100>&time=<unix>
Authorization: Basic base64( SHA1( "set_temp" + value + time + localPassword ) )
```
`command=stat` (signert) gir `currTemp`/`targTemp` i hundredeler grader. `command=info`
krever ingen auth. `localPassword` hentes fra Adax-skyen ved oppsett (se
`docs/finn-localpassword.md`). Reversert fra Adax-appen (com.slabs.smarthome), firmware 2.0.x.

Merk: Adax dokumenterer et *annet* lokalt API (HTTPS port 443, `/api`, med en nøkkel som
settes ved Bluetooth-registrering). Det krever ny Bluetooth-paring, som er akkurat det
denne integrasjonen unngår, så det brukes ikke her. `/client` over HTTP port 80 er det
Adax-appen selv bruker, og det er det som virker på ovnene som er testet.

## Ansvarsfraskrivelse
Uoffisiell, laget for interoperabilitet med egne ovner. Ikke laget av eller tilknyttet Adax;
Adax-navnet og -logoen tilhører Adax og brukes bare for å vise hvilke ovner det gjelder.
Bruk på eget ansvar.

## Lisens
MIT © zanzei26
