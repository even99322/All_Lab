# Online Paper Library (lab network or VPN)
> The paper library opens from the lab network or over the VPN; the program finds the address that works.

## Shortest procedure
1. **Open the menu.** In the Browser choose **Interfaces → Online Paper Library**. ![](paper_menu.png)
2. **Wait a moment.** The status bar shows "Looking for the Online Paper Library (lab network, then VPN)…". Within about 1.5 seconds the library opens in your default browser, and the status bar says which address was used: **lab network** or **VPN**. ![](paper_status.png)

## What the result means
- The library has two addresses: the lab network (internal) `192.168.50.2:8080` and the VPN (external) `100.114.33.20:8080`.
- Both are tried at the same time. When the lab network answers it is used, without waiting for the VPN; otherwise the VPN address is opened.
- The check only knocks on the door (a plain connection test): nothing is sent and nothing is downloaded. The page itself is shown by your own web browser.

## Options and parameters
- Nothing to set. Each time you open the menu both addresses are tried again, so moving between the lab and home needs no change.

## If it does not work
- **"Cannot reach the Online Paper Library on the lab network or over the VPN"**: connect to the lab network, or turn on the VPN, then choose the menu again.
- **"Could not be opened in the default browser"**: the address was found but the system has no default web browser; set one in the system settings.
- **The page opens but does not load**: the server answered the connection but the web page has a problem; try again later or ask the lab administrator.
