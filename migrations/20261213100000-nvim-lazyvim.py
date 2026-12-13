import shutil


def migrate(paths):
    # Only a machine without any Neovim config gets the starter; an existing one stays untouched.
    dest = paths.hypr_config.parent / "nvim"
    if dest.exists():
        print(f"{dest} exists, leaving your Neovim config alone")
        return
    shutil.copytree(paths.dots / "user" / "nvim", dest)
    print(f"installed a LazyVim config in {dest}")
