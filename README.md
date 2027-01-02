<h1 align="center">Cozyland</h1>

<p align="center">A simple, minimal Hyprland rice for Arch-based distros.</p>

<p align="center">
  <img alt="Hyprland 0.57+" src="https://img.shields.io/badge/Hyprland-0.57%2B-86cdf5?style=for-the-badge&labelColor=1a222d&color=86cdf5&logo=hyprland&logoColor=white">
  <img alt="Arch Linux" src="https://img.shields.io/badge/Arch-based-f4b6d0?style=for-the-badge&labelColor=1a222d&color=f4b6d0&logo=archlinux&logoColor=white">
  <img alt="Last commit" src="https://img.shields.io/github/last-commit/Dote3K/Cozyland?style=for-the-badge&labelColor=1a222d&color=86cdf5">
</p>

<p align="center"><a href="#install"><kbd>&nbsp;Install&nbsp;</kbd></a> <a href="#themes"><kbd>&nbsp;Themes&nbsp;</kbd></a> <a href="#components"><kbd>&nbsp;Components&nbsp;</kbd></a> <a href="#keybinds"><kbd>&nbsp;Keybinds&nbsp;</kbd></a> <a href="#configuration"><kbd>&nbsp;Configuration&nbsp;</kbd></a> <a href="#updating"><kbd>&nbsp;Updating&nbsp;</kbd></a></p>

<p align="center"><img alt="Rosé Pine with its colors taken from the wallpaper" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/hero.jpg"></p>

Pick a theme and the whole desktop follows it: login and lock screens, bar, launcher, GTK and Qt apps, terminal, Neovim, VS Code, Zed, Zen. You can also change the style of each part on its own. The bar has ten.

Press <kbd>Super</kbd> <kbd>Space</kbd> for the menu. Themes, styles, wallpapers and most settings are in there, so you rarely have to open a config file.

<table>
  <tr>
    <td width="50%"><img alt="Hanami" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/desktop-hanami.jpg"></td>
    <td width="50%"><img alt="Catppuccin Latte" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/desktop-catppuccin-latte.jpg"></td>
  </tr>
  <tr>
    <td width="50%"><img alt="Catppuccin Mocha" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/desktop-catppuccin-mocha.jpg"></td>
    <td width="50%"><img alt="Green Lush" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/desktop-green-lush.jpg"></td>
  </tr>
</table>

## Install

> [!IMPORTANT]
> Cozyland is meant for a fresh install of Arch, or a distro based on it, on x86_64. Your repos need Hyprland 0.57 or newer, and you need about 10 GB of free space.

```sh
bash <(curl -fsSL https://raw.githubusercontent.com/Dote3K/Cozyland/main/install.sh)
```

Run it as your normal user. You pick a theme, some apps, and `paru` or `yay`, then see the full plan before anything is installed. Reboot when it's done and choose **Hyprland (uwsm-managed)** on the login screen.

> [!NOTE]
> Any config the installer replaces is renamed to `<name>.bak.<date>` first, so your old setup is still there.

<details>
<summary><b>Installer options</b></summary>
<br>

Clone the repo first, then add options to `install.sh`:

```sh
git clone https://github.com/Dote3K/Cozyland.git ~/.local/share/cozyland
~/.local/share/cozyland/install.sh --dry-run
```

| Option | What it does |
|---|---|
| `--dry-run` | show the plan and stop |
| `--yes` | ask nothing, use the defaults and the options below |
| `--theme NAME` | starting theme |
| `--apps LIST` | apps to install, separated by commas, or `none` |
| `--aur-helper NAME` | `paru`, `yay` or `none` |
| `--no-packages` | skip packages and services |

</details>

## Themes

<kbd>Super</kbd> <kbd>Shift</kbd> <kbd>T</kbd> opens the theme picker.

<table>
  <tr>
    <td align="center" width="33%"><img alt="Abyssal Wave" src="themes/abyssal-wave/preview.png"><br>Abyssal Wave</td>
    <td align="center" width="33%"><img alt="Amethyst Aura" src="themes/amethyst-aura/preview.png"><br>Amethyst Aura</td>
    <td align="center" width="33%"><img alt="Catppuccin Latte" src="themes/catppuccin-latte/preview.png"><br>Catppuccin Latte</td>
  </tr>
  <tr>
    <td align="center" width="33%"><img alt="Catppuccin Mocha" src="themes/catppuccin-mocha/preview.png"><br>Catppuccin Mocha</td>
    <td align="center" width="33%"><img alt="Green Lush" src="themes/green-lush/preview.png"><br>Green Lush</td>
    <td align="center" width="33%"><img alt="Gruvbox Dark" src="themes/gruvbox/preview.png"><br>Gruvbox Dark</td>
  </tr>
  <tr>
    <td align="center" width="33%"><img alt="Hanami" src="themes/hanami/preview.png"><br>Hanami</td>
    <td align="center" width="33%"><img alt="Kanagawa Lotus" src="themes/kanagawa-lotus/preview.png"><br>Kanagawa Lotus</td>
    <td align="center" width="33%"><img alt="Matcha" src="themes/matcha/preview.png"><br>Matcha</td>
  </tr>
  <tr>
    <td align="center" width="33%"><img alt="Nord" src="themes/nord/preview.png"><br>Nord</td>
    <td align="center" width="33%"><img alt="Oxocarbon" src="themes/oxocarbon/preview.png"><br>Oxocarbon</td>
    <td align="center" width="33%"><img alt="Rosé Pine" src="themes/rosepine/preview.png"><br>Rosé Pine</td>
  </tr>
  <tr>
    <td align="center" colspan="3"><img alt="Tokyo Night" src="themes/tokyonight/preview.png" width="33%"><br>Tokyo Night</td>
  </tr>
</table>

Wallpapers come from [cozypapers](https://github.com/Dote3K/cozypapers) and are downloaded when you need them. Put your own in `~/Pictures/Wallpapers/<theme>/`. GIFs and videos work too.

You can also take the colors from your wallpaper, or make a theme out of any base16 or base24 scheme:

```sh
cozy set palette wallpaper
cozy theme import scheme.yaml
```

## Components

Every style works with every theme. Change them in the menu, or from a terminal:

```sh
cozy set components.bar.style pills
```

### Bar

<table>
  <tr>
    <td align="center"><code>pills</code></td>
    <td><img alt="pills style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/bar-pills.jpg"></td>
  </tr>
  <tr>
    <td align="center"><code>islands</code></td>
    <td><img alt="islands style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/bar-islands.jpg"></td>
  </tr>
  <tr>
    <td align="center"><code>leaf</code></td>
    <td><img alt="leaf style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/bar-leaf.jpg"></td>
  </tr>
  <tr>
    <td align="center"><code>dashboard</code></td>
    <td><img alt="dashboard style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/bar-dashboard.jpg"></td>
  </tr>
  <tr>
    <td align="center"><code>strip</code></td>
    <td><img alt="strip style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/bar-strip.jpg"></td>
  </tr>
  <tr>
    <td align="center"><code>minimal</code></td>
    <td><img alt="minimal style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/bar-minimal.jpg"></td>
  </tr>
  <tr>
    <td align="center"><code>menubar</code></td>
    <td><img alt="menubar style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/bar-menubar.jpg"></td>
  </tr>
  <tr>
    <td align="center"><code>taskbar</code></td>
    <td><img alt="taskbar style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/bar-taskbar.jpg"></td>
  </tr>
  <tr>
    <td align="center"><code>capsule</code></td>
    <td><img alt="capsule style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/bar-capsule.jpg"></td>
  </tr>
</table>

`vertical` is the tenth. It sits on the left edge of the screen.

### Control center

<table>
  <tr>
    <td align="center" colspan="2"><img alt="dashboard-2 style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/controlcenter-dashboard-2.jpg"><br><code>dashboard-2</code></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img alt="dashboard style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/controlcenter-dashboard.jpg"><br><code>dashboard</code></td>
    <td align="center" width="50%"><img alt="tiles style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/controlcenter-tiles.jpg"><br><code>tiles</code></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img alt="glance style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/controlcenter-glance.jpg"><br><code>glance</code></td>
    <td align="center" width="50%"><img alt="horizon style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/controlcenter-horizon.jpg"><br><code>horizon</code></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img alt="minimal style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/controlcenter-minimal.jpg"><br><code>minimal</code></td>
    <td align="center" width="50%"><img alt="mini style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/controlcenter-mini.jpg"><br><code>mini</code></td>
  </tr>
</table>

### Launcher

<table>
  <tr>
    <td align="center" colspan="2"><img alt="launchpad style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/launcher-launchpad.jpg"><br><code>launchpad</code></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img alt="canvas style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/launcher-canvas.jpg"><br><code>canvas</code></td>
    <td align="center" width="50%"><img alt="postcard style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/launcher-postcard.jpg"><br><code>postcard</code></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img alt="shelf style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/launcher-shelf.jpg"><br><code>shelf</code></td>
    <td align="center" width="50%"><img alt="spotlight style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/launcher-spotlight.jpg"><br><code>spotlight</code></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img alt="minimal style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/launcher-minimal.jpg"><br><code>minimal</code></td>
    <td align="center" width="50%"><img alt="sidebar style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/launcher-sidebar.jpg"><br><code>sidebar</code></td>
  </tr>
</table>

### Everything else

<details>
<summary><b>Notifications</b></summary>
<br>

<table>
  <tr>
    <td align="center" colspan="2"><img alt="panel style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/notifications-panel.jpg"><br><code>panel</code></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img alt="cards style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/notifications-cards.jpg"><br><code>cards</code></td>
    <td align="center" width="50%"><img alt="drift style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/notifications-drift.jpg"><br><code>drift</code></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img alt="minimal style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/notifications-minimal.jpg"><br><code>minimal</code></td>
    <td align="center" width="50%"><img alt="toast style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/notifications-toast.jpg"><br><code>toast</code></td>
  </tr>
</table>

</details>

<details>
<summary><b>Power menu</b></summary>
<br>

<table>
  <tr>
    <td align="center" width="50%"><img alt="slab style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/powermenu-slab.jpg"><br><code>slab</code></td>
    <td align="center" width="50%"><img alt="fullscreen style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/powermenu-fullscreen.jpg"><br><code>fullscreen</code></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img alt="minimal style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/powermenu-minimal.jpg"><br><code>minimal</code></td>
    <td align="center" width="50%"><img alt="icons style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/powermenu-icons.jpg"><br><code>icons</code></td>
  </tr>
</table>

</details>

<details>
<summary><b>Lock screen</b></summary>
<br>

<table>
  <tr>
    <td align="center" width="50%"><img alt="side style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/lock-side.jpg"><br><code>side</code></td>
    <td align="center" width="50%"><img alt="minimal style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/lock-minimal.jpg"><br><code>minimal</code></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img alt="music style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/lock-music.jpg"><br><code>music</code></td>
    <td align="center" width="50%"><img alt="stacked style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/lock-stacked.jpg"><br><code>stacked</code></td>
  </tr>
</table>

</details>

<details>
<summary><b>Login screen</b></summary>
<br>

<table>
  <tr>
    <td align="center" colspan="2"><img alt="card style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/login-card.jpg"><br><code>card</code></td>
  </tr>
  <tr>
    <td align="center" width="50%"><img alt="minimal style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/login-minimal.jpg"><br><code>minimal</code></td>
    <td align="center" width="50%"><img alt="side style" src="https://raw.githubusercontent.com/Dote3K/cozypapers/main/.screenshots/login-side.jpg"><br><code>side</code></td>
  </tr>
</table>

</details>

The volume and brightness popup (`block`, `fill`, `minimal`, `slim`) and fastfetch (`frame`, `minimal`, `panel`, `twin`) have styles too.

<details>
<summary><b>What it's built with</b></summary>
<br>

| | |
|---|---|
| Window manager | [Hyprland](https://hypr.land) |
| Bar | Waybar |
| Launcher and menus | Rofi |
| Control center | Cozyland's own, in GTK 4 |
| Notifications | SwayNC |
| Volume and brightness popup | SwayOSD |
| Power menu | wlogout |
| Lock and idle | Hyprlock, Hypridle |
| Login screen | SDDM |
| Wallpaper | awww, mpvpaper for videos |
| Terminal and shell | kitty, fish |
| Files | Thunar, Yazi |
| Editor | Neovim with LazyVim |

</details>

## Keybinds

> [!TIP]
> <kbd>Super</kbd> <kbd>/</kbd> lists every keybind, including the ones you add.

<table>
  <tr><td><kbd>Super</kbd> <kbd>Space</kbd></td><td>Cozyland menu</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>A</kbd></td><td>launcher</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>C</kbd></td><td>control center</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>T</kbd></td><td>terminal</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>E</kbd></td><td>files</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>B</kbd></td><td>browser</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Q</kbd></td><td>close window</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>1…0</kbd></td><td>go to workspace 1–10</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Shift</kbd> <kbd>1…0</kbd></td><td>move window to workspace 1–10</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>L</kbd></td><td>lock</td></tr>
  <tr><td><kbd>Ctrl</kbd> <kbd>Alt</kbd> <kbd>Delete</kbd></td><td>power menu</td></tr>
</table>

<details>
<summary><b>Windows</b></summary>
<br>

<table>
  <tr><td><kbd>Super</kbd> <kbd>←↑↓→</kbd></td><td>move focus</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Shift</kbd> <kbd>←↑↓→</kbd></td><td>resize</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>←↑↓→</kbd></td><td>move window</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>left-drag</kbd></td><td>move with the mouse</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>right-drag</kbd></td><td>resize with the mouse</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>W</kbd></td><td>float</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>J</kbd></td><td>toggle split</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>G</kbd></td><td>group windows</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Ctrl</kbd> <kbd>H</kbd></td><td>previous window in the group</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Ctrl</kbd> <kbd>L</kbd></td><td>next window in the group</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Shift</kbd> <kbd>F</kbd></td><td>pin</td></tr>
  <tr><td><kbd>Shift</kbd> <kbd>F11</kbd></td><td>fullscreen</td></tr>
  <tr><td><kbd>Alt</kbd> <kbd>Tab</kbd></td><td>next window</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Tab</kbd></td><td>window switcher</td></tr>
</table>

</details>

<details>
<summary><b>Workspaces</b></summary>
<br>

<table>
  <tr><td><kbd>Super</kbd> <kbd>Ctrl</kbd> <kbd>←</kbd></td><td>previous workspace</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Ctrl</kbd> <kbd>→</kbd></td><td>next workspace</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Ctrl</kbd> <kbd>↓</kbd></td><td>nearest empty workspace</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Alt</kbd> <kbd>1…0</kbd></td><td>move window there without following it</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>S</kbd></td><td>scratchpad</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Shift</kbd> <kbd>S</kbd></td><td>move window to the scratchpad</td></tr>
</table>

</details>

<details>
<summary><b>Tools and session</b></summary>
<br>

<table>
  <tr><td><kbd>Super</kbd> <kbd>P</kbd></td><td>screenshot a region</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Alt</kbd> <kbd>P</kbd></td><td>screenshot this monitor</td></tr>
  <tr><td><kbd>Print</kbd></td><td>screenshot all monitors</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>V</kbd></td><td>clipboard history</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>,</kbd></td><td>emoji picker</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Shift</kbd> <kbd>P</kbd></td><td>color picker</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>N</kbd></td><td>notification center</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Alt</kbd> <kbd>G</kbd></td><td>gaming mode</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>K</kbd></td><td>next keyboard layout</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Shift</kbd> <kbd>T</kbd></td><td>choose theme</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Shift</kbd> <kbd>W</kbd></td><td>choose wallpaper</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Alt</kbd> <kbd>←</kbd></td><td>previous wallpaper</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Alt</kbd> <kbd>→</kbd></td><td>next wallpaper</td></tr>
  <tr><td><kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>Esc</kbd></td><td>system monitor</td></tr>
  <tr><td><kbd>Super</kbd> <kbd>Delete</kbd></td><td>log out</td></tr>
</table>

</details>

## Configuration

Updates leave these files alone:

| File | For |
|---|---|
| `~/.config/cozyland/cozyland.toml` | theme, styles, modules, sizes and colors |
| `~/.config/hypr/monitors.lua` | monitors |
| `~/.config/hypr/input.lua` | keyboard, mouse, touchpad |
| `~/.config/hypr/binds.lua` | keybinds |
| `~/.config/hypr/rules.lua` | window rules |

`cozyland.toml` can be as short as this. Run `cozy apply` after editing it.

```toml
theme = "nord"

[components.bar]
style = "islands"

[modules]
disable = ["bluetooth-applet"]

[vars]
deco.gaps_out = 8
```

To change one theme only, put the values you want in `~/.config/cozyland/themes/<name>/theme.toml` and leave the rest out.

| If something breaks | |
|---|---|
| `cozy doctor` | checks the setup and says what is missing |
| `cozy rollback` | goes back to the previous build |
| `cozy reset` | restores a config file to its default, with a backup of yours |

## Updating

```sh
cozy update
```

> [!NOTE]
> This updates Cozyland, not your packages. Keep updating those with `pacman`, `paru` or `yay`.

## License

Cozyland is released under the [GPL-3.0](LICENSE). The wallpapers in the screenshots belong to their artists.
