# pixoocat

A Pixoo 64 watchface with the time, RevenueCat numbers, an animated cat, and a celebration with
sound and the buyer's flag when a sale comes in. Python 3 standard library only: nothing to install.

![The watchface and a sale celebration, with made-up numbers](docs/pixoocat.png)

An unofficial hobby project, not affiliated with or endorsed by Divoom or RevenueCat.

- Top: date, clock, revenue today.
- Bottom: a big cat, and next to it 28-day revenue and active users (active subscriptions if
  RevenueCat returns no user count).
- On a sale: jingle, buzzer, hopping cat, coins, amount, flag.
- `LAST_SALE_PAGE=1` adds a second page, alternating each minute, with the last sale and its flag
  (only with `TRANSPORT=still` or `frames`).

<img src="docs/sale.gif" width="320" alt="Animated sale celebration: a hopping cat, coins, the amount and the buyer's flag">

## What you need

- A Divoom Pixoo 64. Developed and tested on hardware 96 only; hardware 90 and 92 use an older
  API path that is implemented but untested.
- A RevenueCat account, or `run --mock` to try it with made-up numbers.
- A computer that stays on, on the same network as the Pixoo, with Python 3.9 or newer: a Mac, or a
  Raspberry Pi or other Linux machine. Linux support is new and not yet confirmed on a real
  machine: reports are welcome. Windows is untested and has no background service or computer
  sound; `python3 -m pixoocat run` with `SOUND=buzzer` should work.

## Two ways to run it

- **In Home Assistant:** an integration with setup screens, sensors and an event for every sale.
  See [Home Assistant](#home-assistant).
- **On its own:** a small background service on a Mac, Raspberry Pi or other Linux machine. See
  [Setup](#setup).

Use one of them, not both: they would draw over each other on the Pixoo.

## Home Assistant

Pixoocat is in the Home Assistant Marketplace. The steps below need Home Assistant 2026.11 or newer.

1. In Home Assistant, open **Settings -> Marketplace** and search for **Pixoocat**. Home Assistant
   may ask you to connect GitHub first. If it is not in the list yet, select **Add from link** and
   enter `yildirim-emre/pixoocat`.
2. Open Pixoocat, install it, and restart Home Assistant.
3. Open **Settings -> Devices & services -> Add integration**, search for **Pixoocat**, and enter
   your RevenueCat key (a **v2 secret key** with the `charts_metrics:overview:read` permission).
   Your Pixoo is found for you, or type its IP address.

The gear icon on the integration's page has the theme, buzzer, quiet hours and the rest.

You get:

- **Sensors:** revenue today, revenue of the last 28 days, monthly recurring revenue, active users,
  subscriptions and trials.
- **A sale event,** `event.pixoocat_sale`, with the amount, currency, and with webhooks the country
  and product. Its type is `sale`, `renewal`, `trial_converted`, `trial_started` or `test`.
- **A button** that plays a test celebration.

For example, flash a lamp at every sale:

```yaml
triggers:
  - trigger: state
    entity_id: event.pixoocat_sale
    not_from: unavailable
conditions:
  - condition: state
    entity_id: event.pixoocat_sale
    attribute: event_type
    state: [sale, renewal, trial_converted]
actions:
  - action: light.turn_on
    target:
      entity_id: light.office
    data:
      flash: long
```

**Instant sales with webhooks:** in the settings, set "Notice sales by" to "RevenueCat webhook". The
next screen shows the address to enter in RevenueCat. It needs Home Assistant Cloud or your own
public HTTPS address. The address contains a secret, so keep it to yourself.

The Pixoo's buzzer plays at a sale. The jingle does not, because it plays on the computer that runs
pixoocat: use the sale event to play a sound on one of your speakers instead.

## Setup

### With an AI agent

Paste this into an agent that can run commands on your computer, such as Claude Code or Codex. It
downloads pixoocat and sets it up with you; there is nothing to download first.

```text
Set up pixoocat for me on this computer: clone https://github.com/yildirim-emre/pixoocat and follow its AGENTS.md.
```

Use it on the computer that will stay on. The agent will ask you to type your RevenueCat key into a
file called `.env`: do that yourself, and never paste the key into the chat.

### By hand

Leave `PIXOO_HOST` blank to have the Pixoo found for you. That asks Divoom's server which devices
share your public IP address; set `PIXOO_HOST` to skip it.

1. `git clone https://github.com/yildirim-emre/pixoocat`, `cd pixoocat`, then
   `cp .env.example .env`
2. In RevenueCat: Project settings -> API keys -> create a **v2 secret key** with the
   `charts_metrics:overview:read` permission. Put it in `.env` as `RC_API_KEY`, and the project id
   (the `proj...` part of the dashboard URL) as `RC_PROJECT_ID`.
3. `python3 -m pixoocat check` prints the numbers if the key works.
   Several apps in separate RevenueCat projects: a secret key belongs to one project, so put one
   key per project in `RC_API_KEY`, separated by commas (leave `RC_PROJECT_ID` blank, or give one
   id per key in the same order). Every number on the display is then the sum over all projects.
   For webhook sales, add the same webhook (same URL, same Authorization value) to each project;
   the sale screen then shows the app's name in place of the product. The name is the project's
   name up to the first colon or dash; `RC_NAMES` (one per key) overrides it. Naming needs the
   `project_configuration:apps:read` permission on each key. A project added during the day
   counts with its UTC day's figure until the next local midnight.
4. `python3 -m pixoocat service install` runs it in the background from now on (macOS, or Linux
   with systemd).

The service must run on a machine on the same network as the Pixoo. If it stops, the display
freezes on the last minute it sent.

### Raspberry Pi and other Linux machines

- The service belongs to your user, so do not install it with `sudo`. It stops when you log out
  unless you run `sudo loginctl enable-linger $USER` once; after that it also starts at boot.
- The clock on the display is the machine's local time. Many are set to UTC:
  `timedatectl` shows the time zone, `sudo timedatectl set-timezone Europe/Berlin` changes it.
- The jingle needs a speaker and one of `pw-play`, `paplay`, `ffplay` or `aplay`. Without a
  speaker, set `SOUND=buzzer`.

### Can it run on a VPS?

Only if the VPS can reach your Pixoo, which sits on your home network. That takes a VPN into that
network, such as a router with WireGuard or a Tailscale subnet router; then set `PIXOO_HOST` to the
Pixoo's address, because finding it automatically only works at home, and `SOUND=buzzer`. If the
VPN needs an extra device at home that is always on, run pixoocat on that device instead.

Do not forward a router port to the Pixoo: the API used here asks for no password, so anyone who
finds the port could control the display.

## Commands

| Command | What it does |
|---|---|
| `python3 -m pixoocat run` | Run in this terminal |
| `python3 -m pixoocat run --mock` | Same with made-up numbers (`--mock-sales` adds fake sales) |
| `python3 -m pixoocat service install` | Install and start the background service |
| `python3 -m pixoocat service restart` | Restart it, e.g. after editing `.env` |
| `python3 -m pixoocat service status` / `logs` / `uninstall` | Manage it |
| `python3 -m pixoocat check` | Test the RevenueCat key |
| `python3 -m pixoocat sale 9.99 --country US --product "PRO YEARLY"` | Play a test celebration |
| `python3 -m pixoocat sound` | Play the sale sounds (`computer`, `buzzer`, `--pattern double`) |
| `python3 -m pixoocat preview --theme sunset` | Write preview images to `preview/` |
| `python3 -m pixoocat restore` | Give the display back to the Pixoo's own faces |

## Themes

![Six themes: dark, ocean, sunset, grape, forest and night](docs/themes.png)

`THEME=grape` (purple, the default), `dark` (black), `ocean`, `sunset`, `forest`, or `sky`, which
follows the time of day (night with stars, dawn, daytime blue, dusk).

`NIGHT_THEME` sets a different theme for the quiet hours, while the cat sleeps: for example
`THEME=grape` with `NIGHT_THEME=night` shows grape by day and the starry night from 23:00 to
08:00. `night` is the sky theme's night look at any hour.

## How sales are detected

- `SALE_SOURCE=poll` (default): today's revenue is read every `POLL_SECONDS`; when it goes up the
  difference is celebrated. No setup, but it is up to one poll late, it cannot know the country or
  product, and free trial starts are not announced.
- `SALE_SOURCE=webhook`: RevenueCat pushes each event, the same mechanism as its Slack messages.
  Instant, with country, product, renewals, trial conversions and trial starts.

### Webhook setup

Webhooks are optional: `SALE_SOURCE=poll` needs none of this. For webhooks RevenueCat needs a
public HTTPS address that reaches this machine. Any tunnel or reverse proxy will do, as long as it
forwards `/webhook/revenuecat`, path unchanged, to `http://127.0.0.1:8787` and passes the
`Authorization` header on. Publish only that path.

1. Pick a long random secret and set `SALE_SOURCE=webhook` and `WEBHOOK_AUTH=<secret>` in `.env`.
2. Make the address public in one of the ways below.
3. In RevenueCat: Integrations -> Webhooks -> add `https://<your address>/webhook/revenuecat` with
   the same secret as the Authorization header. Send a test event; the service log shows it.

**Tailscale Funnel** gives this machine a public address without opening router ports or owning a
domain. The author uses this one:

`tailscale funnel --bg --set-path=/webhook/revenuecat http://127.0.0.1:8787/webhook/revenuecat`

The first run prints a link to enable Funnel for the tailnet. The address is
`https://<machine>.<tailnet>.ts.net`, and `tailscale funnel reset` takes it down again.

**Cloudflare Tunnel** also needs no open ports, but does need a domain on Cloudflare. Create a
[locally managed tunnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/local-management/)
and use these ingress rules (not tested with this project):

```yaml
ingress:
  - hostname: pixoo.example.com
    path: ^/webhook/revenuecat$
    service: http://127.0.0.1:8787
  - service: http_status:404
```

**Your own server or reverse proxy** (Caddy, nginx, ...) works too: forward that one path over HTTPS.

With `WEBHOOK_AUTH` set, every route on that port requires the secret (with or without a `Bearer `
prefix), and rejected calls are logged with the reason. Without it the server only listens on
127.0.0.1, whatever `HTTP_HOST` says, because `/health` shows your revenue. Webhook amounts are always in USD.

In webhook mode the service still watches today's revenue. If it rises and no webhook event
accounts for the rise within 90 seconds, the sale is celebrated anyway, with the amount only
(`SALE_FALLBACK=0` turns this off). A sale the webhook did report is not celebrated twice: the
two are matched by amount, within 5%. Renewals reach RevenueCat's revenue figure about 8 hours
after their webhook (seen on 3 of 3 renewals, cause unknown), so a webhook sale stays remembered
for 12 hours and a later rise of the same amount is not celebrated again. This memory is lost on
a restart. If real sales only ever arrive this way, check the webhook
integration's filters in RevenueCat (environment, app, event types): its test event is a sandbox
event, so a sandbox-only filter passes the test and drops every real sale.

## Sound

`SOUND=both|computer|buzzer|off` (`mac` still works for `computer`). The Pixoo only has a one-pitch buzzer, so its part is a rhythm
(`BUZZER_PATTERN=fanfare|double|beeps`). The melodic jingle plays on the computer running the
service; set `MAC_SOUND=/path/to/file` to use your own sound. `QUIET_HOURS=23-8` mutes both.

## Things worth knowing

- `TRANSPORT=animated` (default): a looping cat (tail swish and a blink) uploaded once. The clock and the
  three numbers are text the Pixoo draws on top in its own fonts (`CLOCK_FONT`, `VALUE_FONT`,
  0-7), so they change with no upload and no loading screen. The loading screen shows only when
  the picture itself changes: at start, at a sale, when the cat falls asleep or wakes, at
  midnight, and every `REFRESH_MINUTES` (default 60, which also repairs the face if the Pixoo
  restarted or was switched to another face). Every picture in this mode is an animation, never a
  single still frame: see the [device notes](docs/pixoo-notes.md). Switching to `still` may restart the
  Pixoo once; the service retries by itself.
- `TRANSPORT=still`: once a minute the service clears the display and sends one still
  picture. The cat changes pose and the stats page changes each minute, and the cat sleeps during
  `QUIET_HOURS`. A celebration is a two-frame loop (the cat hops) that is up about 3 seconds
  after the sale.
- `TRANSPORT=frames`: a 4-frame looping animation (tail swish), re-sent every minute. The Pixoo
  shows its loading screen until the last frame arrives (about 1.4 s per frame on hardware 96),
  and a celebration is the full 8-frame animation after about 11 seconds of loading.
- "TODAY" counts from local midnight (`TODAY_FROM=local`, the default). RevenueCat only reports
  whole UTC days, so the service notes the figure of the UTC day in progress at local midnight
  (kept in `day.json`) and shows everything since. If it was not running in the 10 minutes before
  midnight, TODAY is the UTC day's figure (reset at 00:00 UTC) until the next midnight.
  `TODAY_FROM=utc` always shows the UTC day.
- The last sale is remembered in `state.json`.

## Development

`python3 -m unittest discover -s tests` runs the tests. They need no Pixoo, no RevenueCat key and
no network.

The Home Assistant integration is in `custom_components/pixoocat`. Its `engine` folder is a copy of
the code in `pixoocat/`: edit the original, then run `python3 tools/sync_engine.py`. Its own tests
need Python 3.14: `pip install -r tests_ha/requirements.txt`, then `python -m pytest`.

[docs/pixoo-notes.md](docs/pixoo-notes.md) lists what the Pixoo's local API does and does not do,
including what made it restart. Read it before changing how pictures are sent.

## License

[MIT](LICENSE)
