"""The app window: first-time setup, sign-in, forwarding and custom messages."""

import logging
from pathlib import Path

import flet as ft
from telethon import TelegramClient, errors

from .chats import Chat, load_chats
from .config import Settings, parse_credentials
from .engine import Forwarder
from .problems import describe

logger = logging.getLogger(__name__)

TITLE = "Telegram Message Forwarder"
API_PAGE = "https://my.telegram.org/apps"
LOG_LINES = 100


def create_client(session: Path, settings: Settings) -> TelegramClient:
    return TelegramClient(
        str(session), settings.api_id, settings.api_hash, device_model=TITLE
    )


class ChatPicker(ft.Column):
    """A searchable list of chats with checkboxes."""

    def __init__(self, title: str, chats: list[Chat], selected, on_change=None):
        super().__init__(
            expand=True, spacing=8, horizontal_alignment=ft.CrossAxisAlignment.STRETCH
        )
        self.chats = chats
        self.selected = {chat.id for chat in chats} & set(selected)
        self.on_change = on_change
        self.title = title
        self.heading = ft.Text(weight=ft.FontWeight.W_600)
        self.search = ft.TextField(
            hint_text="Search", dense=True, prefix_icon=ft.Icons.SEARCH, on_change=self._show
        )
        self.items = ft.ListView(expand=True, spacing=0)
        self.controls = [self.heading, self.search, self.items]
        self._show()

    def _show(self, _=None):
        query = (self.search.value or "").strip().casefold()
        self.items.controls = [
            ft.Checkbox(label=chat.title, value=chat.id in self.selected, data=chat.id,
                        on_change=self._toggle)
            # Picked chats come first so they aren't lost in a long list.
            for chat in sorted(self.chats, key=lambda chat: chat.id not in self.selected)
            if query in chat.title.casefold()
        ] or [ft.Text("No chats found", color=ft.Colors.ON_SURFACE_VARIANT)]
        self._count()

    def _count(self):
        self.heading.value = f"{self.title} ({len(self.selected)})"

    def _toggle(self, event):
        if event.control.value:
            self.selected.add(event.control.data)
        else:
            self.selected.discard(event.control.data)
        self._count()
        if self.on_change:
            self.on_change()


class App:
    def __init__(self, page: ft.Page, folder: Path, client_factory=create_client):
        self.page = page
        self.settings_file = folder / "settings.json"
        self.session_file = folder / "account.session"
        self.settings = Settings.load(self.settings_file)
        self.client_factory = client_factory
        self.client = None
        self.engine: Forwarder | None = None
        self.phone = ""

    async def start(self):
        self.page.title = TITLE
        self.page.padding = 24
        self.page.theme = self.page.dark_theme = ft.Theme(color_scheme_seed=ft.Colors.BLUE)
        self.page.window.min_width, self.page.window.min_height = 640, 560
        self.page.window.width, self.page.window.height = 860, 720
        self.page.window.prevent_close = True
        self.page.window.on_event = self._window_event
        await self.open_account()

    async def _window_event(self, event):
        if event.type == ft.WindowEventType.CLOSE:
            try:
                await self.disconnect()
            finally:
                await self.page.window.destroy()

    async def disconnect(self):
        if self.engine:
            await self.engine.stop()
            self.engine = None
        if self.client:
            client, self.client = self.client, None
            await client.disconnect()

    async def open_account(self, _=None):
        """Go to whichever screen the user needs next."""
        if not self.settings.has_credentials:
            self.show_setup()
            return
        self.show_loading("Connecting to Telegram...")
        try:
            await self.disconnect()
            self.client = self.client_factory(self.session_file, self.settings)
            await self.client.connect()
            if await self.client.is_user_authorized():
                await self.open_main()
            else:
                self.show_phone()
        except Exception as error:
            logger.exception("Could not open the account")
            self.show_failure(describe(error))

    async def open_main(self):
        self.show_loading("Loading your chats...")
        chats = await load_chats(self.client)
        self.engine = Forwarder(self.client, self.add_status, {c.id: c.title for c in chats})
        self.show_main(chats)

    # Simple screens

    def show(self, *controls, centered=False):
        self.page.navigation_bar = None
        self.page.controls = [
            ft.Column(
                list(controls),
                expand=True,
                spacing=16,
                scroll=ft.ScrollMode.AUTO if centered else None,
                width=440 if centered else None,
                alignment=ft.MainAxisAlignment.CENTER if centered else ft.MainAxisAlignment.START,
                horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
            )
        ]
        self.page.horizontal_alignment = (
            ft.CrossAxisAlignment.CENTER if centered else ft.CrossAxisAlignment.STRETCH
        )
        self.page.update()

    def show_loading(self, text: str):
        self.show(ft.Row([ft.ProgressRing(width=20, height=20), ft.Text(text)]), centered=True)

    def show_failure(self, text: str):
        self.show(
            ft.Text("Couldn't connect", size=22, weight=ft.FontWeight.W_600),
            ft.Text(text),
            ft.Row([
                ft.FilledButton("Try again", on_click=self.open_account),
                ft.TextButton("Change API details", on_click=self.show_setup),
            ]),
            centered=True,
        )

    def show_form(self, title, note, fields, button, submit, extra=()):
        """One form for every sign-in step, with the error shown under the fields."""
        problem = ft.Text(color=ft.Colors.ERROR, visible=False)

        async def run(_):
            if action.disabled:
                return
            action.disabled, problem.visible = True, False
            self.page.update()
            try:
                await submit(*[field.value or "" for field in fields])
            except ValueError as error:
                problem.value, problem.visible = str(error), True
            except Exception as error:
                logger.exception("Sign-in step failed: %s", title)
                problem.value, problem.visible = describe(error), True
            action.disabled = False
            self.page.update()

        action = ft.FilledButton(button, on_click=run)
        fields[0].autofocus = True
        fields[-1].on_submit = run
        self.show(
            ft.Text(title, size=22, weight=ft.FontWeight.W_600),
            ft.Text(note),
            *fields,
            problem,
            ft.Row([action, *extra]),
            centered=True,
        )

    def show_setup(self, _=None):
        async def submit(api_id, api_hash):
            self.settings.api_id, self.settings.api_hash = parse_credentials(api_id, api_hash)
            self.settings.save(self.settings_file)
            await self.open_account()

        self.show_form(
            "Connect your Telegram app",
            "Create an app on my.telegram.org, then copy its API ID and API hash here. "
            "They are saved only on this computer.",
            [
                ft.TextField(label="API ID", value=str(self.settings.api_id or "")),
                ft.TextField(label="API hash", password=True, can_reveal_password=True),
            ],
            "Continue",
            submit,
            [ft.TextButton("Open my.telegram.org", url=API_PAGE)],
        )

    def show_phone(self, _=None):
        async def submit(phone):
            phone = "".join(phone.split())
            if not phone:
                raise ValueError("Enter your phone number.")
            await self.client.send_code_request(phone)
            self.phone = phone
            self.show_code()

        self.show_form(
            "Sign in",
            "Enter the phone number of your Telegram account, including the country code.",
            [ft.TextField(label="Phone number", hint_text="+91 98765 43210", value=self.phone)],
            "Send code",
            submit,
            [ft.TextButton("Change API details", on_click=self.show_setup)],
        )

    def show_code(self):
        async def submit(code):
            if not code.strip():
                raise ValueError("Enter the code Telegram sent you.")
            try:
                await self.client.sign_in(self.phone, code.strip())
            except errors.SessionPasswordNeededError:
                self.show_password()
                return
            await self.open_main()

        self.show_form(
            "Enter the code",
            f"Telegram sent a login code to {self.phone}.",
            [ft.TextField(label="Code")],
            "Sign in",
            submit,
            [ft.TextButton("Back", on_click=self.show_phone)],
        )

    def show_password(self):
        async def submit(password):
            if not password:
                raise ValueError("Enter your password.")
            await self.client.sign_in(password=password)
            await self.open_main()

        self.show_form(
            "Enter your password",
            "This account uses two-step verification.",
            [ft.TextField(label="Password", password=True, can_reveal_password=True)],
            "Sign in",
            submit,
        )

    # Main screen

    def show_main(self, chats: list[Chat]):
        postable = [chat for chat in chats if chat.can_post]
        self.sources = ChatPicker("Forward from", chats, self.settings.sources, self.save)
        self.destinations = ChatPicker(
            "Forward to", postable, self.settings.destinations, self.save
        )
        self.recipients = ChatPicker("Send to", postable, [])
        self.keep_author = ft.Switch(
            label="Show who wrote the message", value=self.settings.keep_author,
            on_change=self.save,
        )
        self.toggle_button = ft.FilledButton(
            "Start forwarding", icon=ft.Icons.PLAY_ARROW, on_click=self.toggle_forwarding
        )
        self.summary = ft.Text("Not running", expand=True)
        self.log = ft.ListView(height=96, spacing=2, auto_scroll=True)
        self.pickers = ft.Row(
            [self.sources, ft.VerticalDivider(width=1), self.destinations],
            expand=True, spacing=16, vertical_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self.message = ft.TextField(
            label="Message", multiline=True, min_lines=4, max_lines=8, shift_enter=False
        )
        self.send_button = ft.FilledButton(
            "Send message", icon=ft.Icons.SEND, on_click=self.send_custom
        )
        self.send_result = ft.Text(selectable=True)

        self.forward_view = ft.Column(
            [
                self.pickers,
                ft.Row([self.keep_author, self.summary, self.toggle_button], spacing=16),
                self.log,
            ],
            expand=True,
        )
        self.message_view = ft.Column(
            [self.message, self.recipients, self.send_result,
             ft.Row([self.send_button], alignment=ft.MainAxisAlignment.END)],
            expand=True, visible=False,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        )
        self.show(
            ft.Row(
                [
                    ft.Text(TITLE, size=20, weight=ft.FontWeight.W_600, expand=True),
                    ft.TextButton("Log out", icon=ft.Icons.LOGOUT, on_click=self.confirm_logout),
                ]
            ),
            self.forward_view,
            self.message_view,
        )
        self.page.navigation_bar = ft.NavigationBar(
            destinations=[
                ft.NavigationBarDestination(icon=ft.Icons.FORWARD, label="Forward"),
                ft.NavigationBarDestination(icon=ft.Icons.EDIT, label="Custom message"),
            ],
            on_change=self.change_view,
        )
        self.page.update()

    def change_view(self, event):
        self.forward_view.visible = event.control.selected_index == 0
        self.message_view.visible = not self.forward_view.visible

    def save(self, _=None):
        self.settings.sources = sorted(self.sources.selected)
        self.settings.destinations = sorted(self.destinations.selected)
        self.settings.keep_author = bool(self.keep_author.value)
        self.settings.save(self.settings_file)

    def add_status(self, text: str):
        self.log.controls.append(ft.Text(text, size=12))
        del self.log.controls[:-LOG_LINES]
        self._refresh_summary()
        self.page.update()

    def _refresh_summary(self):
        if self.engine and self.engine.running:
            failed = f", {self.engine.failed} failed" if self.engine.failed else ""
            self.summary.value = f"Running: {self.engine.sent} sent{failed}"
        else:
            self.summary.value = "Not running"

    async def toggle_forwarding(self, _):
        if self.engine.running:
            await self.engine.stop()
        else:
            try:
                self.engine.start(
                    self.sources.selected, self.destinations.selected, self.keep_author.value
                )
            except ValueError as error:
                self.page.show_dialog(ft.SnackBar(ft.Text(str(error))))
                return
        running = self.engine.running
        self.pickers.disabled = self.keep_author.disabled = running
        self.toggle_button.content = "Stop forwarding" if running else "Start forwarding"
        self.toggle_button.icon = ft.Icons.STOP if running else ft.Icons.PLAY_ARROW
        self._refresh_summary()
        self.page.update()

    async def send_custom(self, _):
        if self.send_button.disabled:
            return
        self.send_button.disabled = True
        self.send_result.value = "Sending..."
        self.page.update()
        chosen = [chat for chat in self.recipients.chats if chat.id in self.recipients.selected]
        try:
            failures = await self.engine.broadcast(
                self.message.value or "", [chat.id for chat in chosen]
            )
            lines = [f"Sent to {len(chosen) - len(failures)} of {len(chosen)} chats."]
            lines += [f"{chat.title}: {failures[chat.id]}" for chat in chosen
                      if chat.id in failures]
            self.send_result.value = "\n".join(lines)
            if not failures:
                self.message.value = ""
        except ValueError as error:
            self.send_result.value = str(error)
        finally:
            self.send_button.disabled = False
            self.page.update()

    def confirm_logout(self, _):
        async def log_out(_):
            self.page.pop_dialog()
            await self.log_out()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text("Log out of Telegram?"),
                content=ft.Text("Forwarding stops and you'll need a new code to sign in again."),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda _: self.page.pop_dialog()),
                    ft.FilledButton("Log out", on_click=log_out),
                ],
            )
        )

    async def log_out(self):
        self.show_loading("Logging out...")
        try:
            await self.engine.stop()
            self.engine = None
            if await self.client.log_out():
                self.client = None
            else:
                # The login was already ended elsewhere, so only the file is left.
                await self.disconnect()
                self.session_file.unlink(missing_ok=True)
        except Exception as error:
            logger.exception("Could not log out")
            self.show_failure(describe(error))
            return
        await self.open_account()
