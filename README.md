# Luciole Taildrop for Hyprland

Right-click files in [Luciole](https://noctalia.dev/luciole), choose **Scripts → Send via Tailscale**, and pick a device in Rofi. The action uses [Taildrop](https://tailscale.com/docs/features/taildrop), not SSH. It needs no server, saved device list, or Python packages.

![Send via Tailscale in Luciole’s Scripts submenu](assets/luciole-menu.png)

Built for Hyprland, with no Hyprland-specific commands. The script also works in a Wayland session with a compatible Rofi build and a desktop notification service.

## Install

You need Luciole with [custom scripts](https://docs.noctalia.dev/luciole/scripts/), Python 3.10+, the Tailscale CLI, Rofi, Zenity, `notify-send`, and `bsdtar`. On Arch Linux, with Luciole already installed:

```sh
sudo pacman -S --needed git make python tailscale rofi zenity libnotify libarchive
```

Connect both devices to Tailscale. Run `tailscale file cp --targets` to check which devices can receive files. The picker lists only online targets.

```sh
git clone https://github.com/gilbertorconde/luciole-taildrop-hyprland.git
cd luciole-taildrop-hyprland
make install
```

Run `make install` as your desktop user, not root. It copies the executable to `$XDG_DATA_HOME/luciole/scripts/Send via Tailscale` (normally `~/.local/share/luciole/scripts/`) and replaces any previous copy with that name. Reopen the Scripts submenu. No restart is required.

## Send and receive

1. Select local files or folders, then right-click **on the selection**, not the folder background.
2. Choose **Scripts → Send via Tailscale**. Filter by name or IP, then press Enter. Escape dismisses the picker without sending anything.
3. Zenity shows the current item and transfer progress. **Cancel** stops the current job and skips the remaining items. It cannot recall files already delivered.

Files are sent individually. Each folder becomes a ZIP containing the folder and its contents, including hidden files. Leave enough space in `/tmp` for the largest ZIP. The temporary archive is removed after each transfer, including on cancellation. Selecting a symlink, `/`, or `/tmp` directly is not supported.

On a Linux receiver without an automatic inbox handler, run the following **on the receiving machine** to collect pending files without overwriting existing ones:

```sh
mkdir -p ~/Downloads/Taildrop
tailscale file get --conflict=rename ~/Downloads/Taildrop
```

## Update or remove

Run `git pull --ff-only` followed by `make install` to update. `make uninstall` removes only the installed menu action, not any transferred files.

## Development

Run `make test` with Python and `bsdtar`. The tests exercise device filtering, archive contents and cleanup, progress handling, and cancellation without opening a desktop window or contacting a tailnet.

For a desktop smoke test, reinstall, select a disposable file and folder, and send them to a device you control. Check the file contents and the ZIP on the receiver. Try cancelling during compression as well.

[MIT license](LICENSE)
