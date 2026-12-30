# EDAuto50M

EDAuto50M scans the Elite Dangerous mission board and automatically accepts mining missions worth **exactly 50,000,000 CR** for Gold, Silver, Bertrandite, Gallite, or Indite. It stops at **20/20 accepted missions**.

## Quick start

1. Dock at a station and open **Starport Services**.
2. Double-click **Lancer.cmd** to open the control window.
3. Click **Start** to enable automatic acceptance, then switch back to Elite Dangerous.
4. Keep the game in the foreground and leave the mouse still while the scan runs.

Press **F8** or click **Stop** to stop monitoring without closing the window.

## How scanning works

The first scan starts two seconds after the game comes to the foreground. The app opens the mission board, selects **All**, and scrolls through the list. It skips unreadable rewards and opens only mining offers listed at 50,000,000 CR.

The app checks the financial reward and mineral again in the mission details. It recognizes the following names in English and French.

| English | French |
| --- | --- |
| Gold | Or |
| Silver | Argent |
| Bertrandite | Bertrandite |
| Gallite | Gallite |
| Indite | Indite |

For each match, the app clicks **Accept Mission** once. It waits for the list to return and checks that the accepted mission count has increased by one. It then saves a screenshot of the mission details in `detections` and resumes scanning from the top of the updated list.

The countdown starts when the scan begins. Leave the game on the mission board selector or Starport Services between scans. The next scan starts **10 minutes and 10 seconds after the previous scan began**. If the game is in the background when the timer expires, the app waits for it to return to the foreground.

## When monitoring stops

- At **20/20**, the window stays open. Free up a mission slot before restarting.
- If the counter or button is unreadable, or the count does not confirm acceptance, check your missions in the game before restarting.
- If the game loses focus during navigation or the app encounters an unexpected screen, return to Starport Services and click **Start** again.

## Requirements and limitations

- Use Windows and a 16:9 game window with the default HUD colors and layout. The recommended setup is 2560 × 1440 in borderless mode with the in-game cursor enabled.
- Keep the seven original PNG files in `screens` with their original names. The app loads reference icons from them at startup.
- Windows text recognition runs locally. Poor contrast, layout changes, or recognition errors can cause missed offers or incorrect acceptances. Watch the first few scans.
- The tests use French game screenshots and simulated examples in both languages. The English game layout still needs in-game verification.

## Installation and tests

If the project already has a working `.venv`, use the launcher directly. To set up the environment from scratch, open PowerShell in the project folder and run the following commands.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r app\requirements.txt
```

To run the tests without controlling the game, use this command.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```
