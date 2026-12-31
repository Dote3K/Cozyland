import shutil


def migrate(paths) -> None:
    # Spotify's look was built on Hazy before Sleek; nothing reads the old download any more.
    shutil.rmtree(paths.state / "hazy", ignore_errors=True)
