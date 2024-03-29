"""Starts the app."""

import flet as ft

from forwarder.config import data_dir, setup_logging
from forwarder.lock import AlreadyRunning, acquire
from forwarder.ui import App


def run():
    folder = data_dir()
    setup_logging(folder)
    try:
        handle = acquire(folder / "app.lock")
    except AlreadyRunning:
        handle = None

    async def main(page: ft.Page):
        if handle is None:
            page.add(ft.Text("Telegram Message Forwarder is already open in another window."))
            return
        await App(page, folder).start()

    ft.run(main)


if __name__ == "__main__":
    run()
