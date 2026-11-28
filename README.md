# Browser Profile Picker

**English** | [Português](README.pt-BR.md)

A profile picker for Chromium-based browsers (Microsoft Edge, Google Chrome, Chromium, Brave, Vivaldi, Thorium) on Linux/KDE Plasma. It registers itself as the default handler for `http` and `https` links. When you click a link in any application, a small window asks whether to open it in your **Personal** or **Work** profile, and the link opens in that profile. Windows that are already open are left alone.

The interface and the installer are available in English, Portuguese (Brazil), Spanish, Japanese, Chinese (Simplified), Korean and Russian (see [Languages](#languages)).

The project started as an Edge-only picker, so the Python package and the installed files are still named `edge-profile-picker`.

## Requirements

- Python 3.11 or newer (uses `tomllib`)
- PyQt6 (`python-pyqt6` on Arch/CachyOS)
- At least one Chromium-based browser installed as a native package (see the table below)
- KDE Plasma 6 (`kwriteconfig6`, `kbuildsycoca6`) and `xdg-utils`

### Supported browsers

| Browser | Executables looked up | Data directory |
|---|---|---|
| Microsoft Edge (Stable, Beta, Dev) | `microsoft-edge-stable`, `microsoft-edge`, `microsoft-edge-beta`, `microsoft-edge-dev` | `~/.config/microsoft-edge`, `-beta`, `-dev` |
| Google Chrome (Stable, Beta, Dev) | `google-chrome-stable`, `google-chrome`, `google-chrome-beta`, `google-chrome-unstable` | `~/.config/google-chrome`, `-beta`, `-unstable` |
| Chromium | `chromium`, `chromium-browser` | `~/.config/chromium` |
| Brave | `brave`, `brave-browser`, `brave-browser-stable` | `~/.config/BraveSoftware/Brave-Browser` |
| Vivaldi | `vivaldi-stable`, `vivaldi` | `~/.config/vivaldi` |
| Thorium | `thorium-browser` | `~/.config/thorium` |

Only Edge has been tested for real. The others rely on the same Chromium mechanism (`--profile-directory` and `Local State`) but have not been run. Firefox and its derivatives are not supported because they use a different profile system.

## Installation

Download `browser-profile-picker-<version>.tar.gz` from the [latest release](../../releases/latest), extract it and run the installer:

```sh
tar xzf browser-profile-picker-*.tar.gz
cd browser-profile-picker-*/
./install.sh
```

You can also install from a clone of the repository by running `./install.sh` at its root.

The installer:

1. Checks that PyQt6 is installed and offers to install it with your package manager.
2. Looks for installed Chromium-based browsers. If there are none, it says so (and mentions Firefox if that is all it finds) and changes nothing.
3. Shows which applications currently handle `http`/`https` and asks for confirmation before changing anything.
4. If more than one browser is installed, asks which one to use. The suggestion (press Enter to accept) is your current default browser.
5. Lists the profiles of the chosen browser and asks which one is **Personal** and which one is **Work**. The suggestion comes from the e-mail address: a personal provider (Gmail, Outlook/Hotmail, iCloud, Yahoo, Proton, UOL, BOL…) suggests Personal, a company domain suggests Work. If the e-mails don't settle it, the folder order is used (`Default` first).

   ```
   Chromium-based browsers found:
     1) Microsoft Edge (/usr/bin/microsoft-edge-stable)
     2) Brave (/usr/bin/brave)
   Which browser should be used? [1]
   Microsoft Edge profiles found:
     1) Profile 1 — jane@company.com (Default)
     2) Profile 2 — jane.doe@gmail.com (Profile 1)
   Which of these is the Personal profile? [2]
   Which of these is the Work profile? [1]
   ```

   If the browser doesn't have two profiles yet, the installer tells you to create them and run `./install.sh --reconfigure` afterwards.
6. Only after all the questions does it write files:
   - a backup of the current associations in `~/.local/state/edge-profile-picker/previous_handlers.json`;
   - the application in `~/.local/share/edge-profile-picker/`;
   - the launchers `~/.local/bin/edge-profile-picker` and `~/.local/share/applications/edge-profile-picker.desktop`, using the chosen browser's icon;
   - the configuration in `~/.config/edge-profile-picker/config.toml`. An existing configuration is kept and no questions are asked.
7. Registers the application with `xdg-mime default` and as KDE's `BrowserApplication`, and refreshes the caches (`update-desktop-database`, `kbuildsycoca6`).

Options:

- `./install.sh --yes`: no confirmation and no questions (uses the suggestions).
- `./install.sh --reconfigure`: asks again for the browser and for the Personal and Work profiles, keeping the display names and the cancel behavior.

Nothing else needs to be run afterwards: the next link you click opens the picker. To update an installation after changing the code, run `./install.sh` again.

## Usage

| Action | Mouse | Keyboard |
|---|---|---|
| Open in the Personal profile | **Personal** button | `1` or `P` |
| Open in the Work profile | **Work** button | `2` or `W` |
| Switch button / confirm | — | `←` `→` / `Enter` |
| Change browser or profiles | **Settings…** | `Ctrl+,` |
| Cancel | **Cancel** or close | `Esc` |

The window shows the domain in large type and the full address below it (hover to see all of it). The number keys always work; the letter shortcuts are the initials of the profile names, so in Japanese, Chinese and Korean only `1` and `2` are available.

**Skip the picker when only one profile is in use:** with the option *"Open the link without asking when only one of the profiles has open windows"* turned on in the settings, the link goes straight to the only profile that currently has browser windows, without showing anything. If both or neither have windows, or the browser is not running, the picker appears as usual. See [Tested behavior](#tested-behavior-and-limitations) for how this is detected.

When it is started without a link (the "default browser" icon in the task manager, the menu entry, or another program asking to "open the browser"), it opens the configured browser directly, without the picker.

## Configuration

To change the browser or which profile is Personal and which is Work:

- click **Settings…** in the picker window (after saving, it comes back with the same link and the new settings);
- in the Plasma menu, right-click **Browser Profile Picker → Configure profiles**;
- run `edge-profile-picker --settings`;
- or run `./install.sh --reconfigure` in a terminal.

In the settings window, changing the **Browser** fills in the executable and the data directory and reloads the profile list.

File `~/.config/edge-profile-picker/config.toml`:

```toml
browser = "microsoft-edge"
browser_executable = "/usr/bin/microsoft-edge-stable"
user_data_dir = "/home/user/.config/microsoft-edge"
on_cancel = "nothing"
remember_domains = false
open_in_only_open_profile = false
language = "auto"

[profiles.personal]
label = ""
directory = "Profile 1"

[profiles.work]
label = "Company"
directory = "Default"
```

| Field | Meaning |
|---|---|
| `browser` | Browser identifier: `microsoft-edge`, `microsoft-edge-beta`, `microsoft-edge-dev`, `google-chrome`, `google-chrome-beta`, `google-chrome-unstable`, `chromium`, `brave`, `vivaldi` or `thorium`. Unknown values fall back to `microsoft-edge`. |
| `browser_executable` | Browser executable. If empty or missing, it is detected from `browser`. Older configurations using `edge_executable` still work. |
| `user_data_dir` | The browser's original data directory. Used only to list profiles; it is **never** passed as `--user-data-dir`. |
| `on_cancel` | `nothing` (don't open), `personal` or `work`. |
| `remember_domains` | Reserved for a future "remember per domain" option. Has no effect yet. |
| `open_in_only_open_profile` | `true` opens the link directly in the only configured profile that has open windows; `false` (default) always asks. |
| `language` | `auto` (follow the system) or one of `en`, `pt`, `es`, `ja`, `zh`, `ko`, `ru`. |
| `profiles.*.label` | Text shown on the button. Empty means the translated default (Personal/Work in the current language); a custom name is kept in every language. |
| `profiles.*.directory` | Profile folder inside `user_data_dir` (`Default`, `Profile 1`, …). |

Profiles (name, e-mail and folder) are read from the browser's `Local State` file. That file is only read; no profile data is ever modified.

## Languages

The language is taken from the system, in the same order gettext uses: `LANGUAGE`, `LC_ALL`, `LC_MESSAGES`, `LANG`. If none of them is one of the supported languages, the app uses **English**.

| Code | Language |
|---|---|
| `en` | English |
| `pt` | Português (Brasil) |
| `es` | Español |
| `ja` | 日本語 |
| `zh` | 简体中文 (Traditional Chinese locales also get Simplified Chinese) |
| `ko` | 한국어 |
| `ru` | Русский |

To force a language, pick it under **Language** in the settings window, or set `language` in `config.toml`. The installer, the settings window, the picker, the error messages and the menu entry are all translated. Translations live in `edge_profile_picker/locales/<code>.py`; to add a language, copy `en.py`, translate the values (keep the `{placeholders}`) and add the code to `SUPPORTED_LANGUAGES` in `edge_profile_picker/i18n.py`. The tests check that every catalog has the same keys and placeholders as English.

The Spanish, Japanese, Chinese, Korean and Russian translations have not been reviewed by native speakers yet; corrections are welcome.

## Uninstalling

```sh
./uninstall.sh            # restores the previous associations and removes the app
./uninstall.sh --purge    # also deletes ~/.config/edge-profile-picker
```

Associations are restored only if they still point to the picker, so if you changed your default browser afterwards, that choice is kept. Without a backup, it falls back to the configured browser's `.desktop` file (or another known browser that is installed).

## How it works

```
app → KIO / xdg-open → edge-profile-picker -- <url>
                         ├─ validates the URL (http/https only, with a host, no control characters)
                         ├─ shows the picker (PyQt6)
                         └─ <browser> --profile-directory=<folder> -- <url>
```

- The browser is started with `subprocess.Popen` and an argument list, without `shell=True`, in its own session.
- The `--` before the URL prevents it from being parsed as a browser option.
- If the configured profile folder doesn't exist, the app shows an error instead of starting the browser, which would create a new profile.

## Tested behavior and limitations

Tested with Microsoft Edge 158.0.4370.33 on CachyOS (Plasma, Wayland), with windows of both profiles open:

| Check | Result |
|---|---|
| `--profile-directory=Default <url>` with Edge running | The new process prints "Opening in existing browser session", hands the URL over through `SingletonSocket` and exits with code 0. |
| `--profile-directory="Profile 1" <url>` | Same behavior. |
| Processes after the test | Still a single main `msedge` process (same PID). No isolated instance and no other `user-data-dir`. |
| Sessions | No profile was closed or restarted. |

Chromium behavior the app relies on. The last two items were not tested on this machine because they require closing browser windows:

- If the profile already has an open window, the URL opens in a **new tab in that profile's most recently active window**. Chromium offers no way to pick a specific window when the same profile has several.
- If the profile has no open window, the browser opens a new window for that profile and leaves the other profile's windows alone.
- If the browser is not running, the process started by the picker becomes the browser, already in the chosen profile. It keeps running after the picker exits.

Detecting which profiles are open (for the "only one profile has open windows" option) uses two things the browser itself maintains:

- `profile.last_active_profiles` in `Local State`: Chromium adds a profile when one of its windows opens and removes it when the last one closes.
- `SingletonLock` in the data directory: a link to `<hostname>-<pid>` of the running browser. If that process is gone, the list above is the one saved at exit and is ignored.

Measured with Edge 158: opening a window of a profile shows up in `Local State` in under half a second; closing the last window of a profile takes about 10 seconds to be written (Chromium batches these writes). During those 10 seconds the picker still appears, which is the safe side. Nothing here reads tabs, history or any other profile data.

Known limitations:

- **"Default browser" icon in the task manager** (`preferred://browser`): it now points to the picker and, without a link, opens the browser directly. However, browser windows are not grouped under that icon. To get grouping back, pin the browser itself to the task manager instead of the "default browser" entry.
- **Focus on Wayland**: KWin's focus stealing prevention may only highlight the browser window in the task manager instead of raising it. This is controlled by the compositor, not by the app.
- **Window position**: on Wayland, KWin places the window (new dialogs are centered by default). On X11, Qt centers it on the screen.
- **Flatpak and Snap** are not detected automatically. For a Flatpak, set the exported executable by hand (for example `/var/lib/flatpak/exports/bin/com.microsoft.Edge`) and the data directory inside `~/.var/app/<id>/config/…`. Untested.
- Only `http` and `https` are registered. Local `.html` files keep opening in whatever application was already associated with them.

## Development

```
edge_profile_picker/
  main.py               arguments and main flow
  i18n.py               language detection and translation
  locales/              one message catalog per language
  url_handler.py        URL validation
  browsers.py           catalog and detection of Chromium-based browsers
  profile_manager.py    reads profiles from Local State (read-only)
  browser_launcher.py   starts the browser with --profile-directory
  config_manager.py     reads and writes config.toml
  installer.py          XDG/KDE registration, prompts, backup and restore
  ui/profile_picker.py  picker window
  ui/settings_dialog.py settings window
tests/                  unittest tests (no Qt or display needed)
```

Run the tests:

```sh
python3 -m unittest discover -s tests -t .
```

Publishing a release:

1. Update `__version__` in `edge_profile_picker/__init__.py` (for example `1.1.0`).
2. Commit and create a matching tag: `git tag v1.1.0 && git push origin main v1.1.0`.
3. The [release.yml](.github/workflows/release.yml) workflow runs the tests, checks that the tag matches `__version__`, builds the `.tar.gz` and its `.sha256`, and publishes the release with notes generated from the commits.

The [ci.yml](.github/workflows/ci.yml) workflow runs the tests on every push and pull request.

Run without installing:

```sh
python3 -m edge_profile_picker https://example.com
python3 -m edge_profile_picker --settings
```

## License

[MIT](LICENSE)
