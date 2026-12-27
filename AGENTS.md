# Guide for AI agents

pixoocat shows RevenueCat numbers on a Divoom Pixoo 64. It is plain Python 3.9+ with no packages to
install. [README.md](README.md) explains every feature; `.env.example` lists every setting.

If the user runs Home Assistant and wants it there, follow "Home Assistant" in the README instead of
the steps below. The rules still apply.

If the user asked you to install it, follow "Installing". To change the code, see "Changing the code".

## Rules

- **Never ask for the RevenueCat key in the chat, and never print `.env`.** The user types the key
  into `.env` themselves. Once it is there, do not read or search the file: change a setting by
  replacing its one line, without showing the rest.
- Never forward a router port to the Pixoo. Its local API has no password.
- Ask before making a webhook address public, before using `sudo`, and before replacing an existing
  installation.
- You cannot see the Pixoo, and it can report success while showing nothing. Ask the user what is
  on it.

## Installing

This must happen on the computer that will stay on, on the same network as the Pixoo. If that is
another computer than this one, tell the user first.

If you do not have the project yet, clone it to a permanent place, because the background service
runs from that folder: `git clone https://github.com/yildirim-emre/pixoocat ~/pixoocat`. Do not use
a temporary folder, or on a Mac Desktop, Documents or Downloads, which macOS can block background
programs from reading. If `~/pixoocat` already exists, look at it and ask before changing it.

Run everything below from the project folder.

1. **Look first.** `python3 --version` must be 3.9 or newer. `python3 -m pixoocat service status`
   should say "Not installed."; if not, it is already set up, so ask what the user wants changed.
2. **Create the settings file**, keeping one that exists: `[ -e .env ] || cp .env.example .env`
3. **Find the Pixoo.** `python3 -m pixoocat discover` lists the ones on this network. It asks
   Divoom's server which devices share the public IP address. One result: leave `PIXOO_HOST` blank.
   Several: ask which one, and set `PIXOO_HOST` and `PIXOO_PORT`. None: ask for the Pixoo's IP
   address.
4. **Ask about preferences**, or keep the defaults, and set them in `.env` before the key goes in:
   - `SOUND`: `both`, `computer`, `buzzer` or `off`
   - `THEME`: `grape` (purple, the default), `dark`, `ocean`, `sunset`, `forest`, `night` or `sky`
   - `QUIET_HOURS`: no sound during these hours, for example `23-8`
   - `SALE_SOURCE`: suggest `poll`. `webhook` also shows the buyer's country and the product, but
     needs a public address: see "Webhook setup" in the README, and do it after everything else works.
5. **Try it with made-up numbers.** `python3 -m pixoocat run --mock` takes over the display and runs
   until stopped, so start it in the background. Ask the user what they see, then stop it.
6. **Have the user add the key.** Ask them to open `.env` in an editor and fill in:
   - `RC_API_KEY`: in RevenueCat, Project settings -> API keys, a new **v2 secret key** with the
     `charts_metrics:overview:read` permission
   - `RC_PROJECT_ID`: the `proj...` part of the dashboard URL

   For several projects, see "By hand" in the README.
7. **Test the key.** `python3 -m pixoocat check` prints the user's revenue, or says what is wrong.
8. **Start the background service.** `python3 -m pixoocat service install`. On Linux, do not use
   `sudo` for this. If it prints a `loginctl` command for starting at boot, offer that to the user.
9. **Confirm it works.** `python3 -m pixoocat service logs` should have a line starting with
   "showing:". Then run `python3 -m pixoocat sale 9.99 --country US` and ask the user whether the
   celebration appeared. During `QUIET_HOURS` it makes no sound.

Finish by telling the user how to change a setting (edit `.env`, then
`python3 -m pixoocat service restart`) and how to remove it
(`python3 -m pixoocat service uninstall`, then `python3 -m pixoocat restore`).

## If something fails

- **"No route to host" or a timeout from the Pixoo:** check that it is on and on the same network.
  Your own sandbox may also block the local network. On a Mac, so can System Settings -> Privacy &
  Security -> Local Network, and a program left running from a closed SSH session loses access: use
  the background service there.
- **`RC_API_KEY is missing`:** the user has not saved `.env`, or saved it in another folder.
- **The display is frozen on an old time:** the service has stopped. Look at `service status` and
  `service logs`.
- **The clock is wrong:** it shows the computer's local time, so check the computer's time zone.
- **Windows:** there is no background service. Run `python3 -m pixoocat run` with `SOUND=buzzer`.

## Changing the code

- Run the tests with `python3 -m unittest discover -s tests`. They need no Pixoo, key or network.
- Keep to the standard library.
- `custom_components/pixoocat/engine` is a copy of `pixoocat/`. Never edit it: change the original and
  run `python3 tools/sync_engine.py`. The integration's tests are in `tests_ha` (see the README).
- Read [docs/pixoo-notes.md](docs/pixoo-notes.md) before changing how pictures or text are sent:
  some commands make the Pixoo restart.
- Never commit `.env`, `state.json`, `day.json` or logs.
