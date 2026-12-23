# Path of Exile 2 price overlay

A desktop overlay that shows the poe.ninja price of the Path of Exile 2 item you are looking at. It reads the item text the game copies to the clipboard. It does not inject into the game or read game memory. Manual use reads the clipboard after you press Ctrl+C. Hover mode can send that same Ctrl+C, and only while hover mode is on and Path of Exile 2 is the focused window.

## What you do to see a price

1. Start the overlay.
2. In Path of Exile 2, hover the item.
3. Press **Ctrl+C**. The game copies the item text.
4. The overlay reads that clipboard text and shows the poe.ninja price.

True hover detection is not available without reading the game. Clipboard copy is the trigger.

**Hover mode** watches for item changes without a manual copy. The default shortcut is **F10**, which Path of Exile 2 does not use for a default action. Press it to turn hover mode on, and press it again to turn hover mode off. The overlay shows the current shortcut and whether hover mode is on or off. Use **Change shortcut** and press a new key if you want a different shortcut. The choice is saved in `~/.poe2-overlay/settings.json` (`%USERPROFILE%\.poe2-overlay\settings.json` on Windows).

While hover mode is on, and only while Path of Exile 2 is the focused window, the overlay sends Ctrl+C and reads the copied item text. If the item under the cursor changes, the price updates. If the clipboard text is not an item, the last price stays. Turning the shortcut off stops the scan. Manual Ctrl+C still works.

You can also type an item name in **Search**. Matching ignores case and accepts a partial name. A regular expression works too, for example `head.*hunter` or `/divine orb/`. Suggestions appear as you type. Click a suggestion to show that item's price.

The window opens smaller than a full price sheet, and you can resize it from the edges. The size is saved in the settings file. Tabs keep the overlay short: **Price** shows the item and the progress bar, **Search** finds an item by name, **Hover** holds hover mode and its shortcut, and **Settings** holds the Close choice.

Hide the overlay with **Hide**. A hidden overlay does not cover the game. Copy another item to show it again. Drag the title bar to move it. The window stays on top while it is visible.

The **Settings** tab also has **Just meter**. It is off by default. When it is on, the overlay shows only the item name, the Divine, Exalted, and Chaos prices, and the progress bar with those marks. The other tabs and the rest of the window chrome are hidden. The title bar stays so the window can be moved or closed, and **Settings** on that bar turns Just meter off. The choice is saved in the same settings file.

The **Settings** tab also has an **Opacity** slider. It changes how transparent the overlay window is, from 30% to 100%. The default is fully opaque, so the price stays easy to read. The choice is saved in the same settings file.

The **Settings** tab chooses what **Close** and the window close button do. **Hide in tray** is the default: the overlay hides and the tray icon stays. **Close without asking** quits immediately. **Ask before closing** shows Quit and Cancel. The choice is saved in the same settings file as the hover shortcut. The tray **Quit** command still exits immediately, with no confirmation.

A tray icon appears while the overlay is running. On Windows it is a high-contrast gold mark from `assets/tray-icon.ico`, sized for the notification area. Right-click it for **Update**, **Show**, and **Quit**. The menu uses a 14 pt menu font with white text on a dark background so the commands stay readable. **Update** downloads the newest stable GitHub release from [Zubr669/-poe2_price-overlay-zubr](https://github.com/Zubr669/-poe2_price-overlay-zubr), installs it, and restarts the overlay. A stable release is a GitHub release that is not a draft and not a prerelease. Drafts and prereleases are not installed. If that release is already installed, Update says the overlay is already up to date. If GitHub cannot be reached, Update says so and leaves the installed files alone. If the repository has no stable release, Update says that no stable GitHub release exists and leaves the installed files alone. **Refresh** on the overlay still fetches prices from poe.ninja again and redraws the current item. On Windows the tray uses the Python standard library. No extra tray package is required. If the tray cannot start, the overlay window still works. Use Hide, Close, Search, the title bar, and Refresh on the window.

## Run on Windows

Path of Exile 2 is played on Windows. This project is plain Python and tkinter, which the Windows Python installer includes.

1. Install Python 3 from [python.org](https://www.python.org/downloads/). Enable **tcl/tk and IDLE** and **Add python.exe to PATH**.
2. Copy this folder onto the Windows PC.
3. Double-click `Poe2PriceOverlay.exe`. It is a windowed program, so it starts the overlay with `pyw` or `pythonw` and shows no console window. `start.bat` does the same thing if you prefer the batch file.

To start it from a Command Prompt without leaving that prompt attached to the overlay:

```bat
cd poe2-overlay
start "" pyw -3 overlay.pyw
```

Price lookup commands such as `py -3 overlay.py --lookup "Divine Orb"` still use the normal console, because they print text.

Currency pictures need Pillow (`py -3 -m pip install pillow`). If Pillow is missing, the overlay still shows the text prices. The Windows tray icon is the bundled `assets/tray-icon.ico` file and does not need an extra package.

## Run on Linux

```bash
sudo apt-get install python3-tk python3-pil xclip
./install-linux.sh
```

The installer copies the overlay to `~/.local/share/poe2-price-overlay`, writes the launcher `~/.local/bin/poe2-overlay`, and adds a desktop entry. Pass `--prefix DIR` to install somewhere else. After install, start the overlay with `poe2-overlay` if `~/.local/bin` is on `PATH`, or run `./start.sh` from this folder.

`xclip` is required so the overlay can read the clipboard.

## Other commands

Look up one item and print the live result:

```bash
python3 overlay.py --item-file samples/headhunter.txt
python3 overlay.py --lookup "Divine Orb" --json
```

Check for a stable GitHub release without opening the overlay:

```bash
python3 overlay.py --update
```

Open the overlay on a sample copied item:

```bash
python3 overlay.py --show-item samples/headhunter.txt
```

## How prices are fetched

The overlay calls the public poe.ninja economy endpoints for Path of Exile 2:

- League list: `GET https://poe.ninja/poe2/api/economy/leagues`
- Exchange categories such as currency, essences, and runes: `GET https://poe.ninja/poe2/api/economy/exchange/current/overview`
- Unique items and tablets: `GET https://poe.ninja/poe2/api/economy/stash/current/item/overview`

The first league in that list is the current challenge league. Prices are stored in divine orbs, with exalted and chaos equivalents from poe.ninja's rates.

The overlay shows the Divine, Exalted, and Chaos values in the same large font, with the poe.ninja currency picture beside each line when that image can be fetched. If a picture cannot be fetched, the text price stays. Listing count uses a small font. A bar under those values visualizes the Divine price on a log scale. The solid filled part of the bar uses a dark amber color for one item, so the scale marks stay readable. When the copied item text includes a stack size above 1, a second darker transparent fill continues to the value of the whole stack. The clipboard line `Stack Size: 8/10` means 8 items are in the stack, and the extra fill uses that current count. A copied item with no stack size shows only the solid bar. A full bar means 2,000 Divine Orbs. A price at or below 0.001 Divine leaves the bar empty. Prices above 2,000 Divine fill the bar completely. Arrows above and below the bar mark 1 Divine Orb. The same scale also marks 1 Exalted Orb and 1 Chaos Orb, using each currency's current Divine value from poe.ninja.

Responses are cached on disk for 30 minutes under `~/.poe2-overlay/cache` (`%USERPROFILE%\.poe2-overlay\cache` on Windows). Later lookups reuse that cache. Conditional requests send the previous ETag. If poe.ninja is unreachable and a cache exists, the overlay shows the cached price and says the cache is stale. If there is no cache, it says poe.ninja is unreachable.

## Limits

- The player must hover the item and press Ctrl+C. The overlay does not see the item by itself.
- poe.ninja prices currency, fragments, essences, runes, uniques, and similar catalogued items. Rare and magic gear usually has no overview price, and the overlay says so.
- Unique prices are the overview estimate for that name and base. Roll-specific values are not calculated.
- Precursor tablets are matched by Normal, Magic, or Rare when the copy includes that rarity.
- Item text must be the English client copy that starts with `Item Class:`.
- This overlay was built and checked on Linux. Path of Exile 2 was not run on that machine. On Windows, use `Poe2PriceOverlay.exe` or `start.bat` as described above.
- poe.ninja's economy API is public but unversioned. A future poe.ninja change can break lookups until this overlay is updated.
