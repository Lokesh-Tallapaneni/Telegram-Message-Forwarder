# Telegram Message Forwarder

A Windows desktop app that forwards new messages from your Telegram groups and channels to other
ones. It can also send one message to several chats at once. It works through your own Telegram
account, not a bot.

![Forwarding from two channels to two chats](docs/forward.png)

The chats in these screenshots are examples.

## Before you start

- Windows 10 or 11
- Python 3.10 or newer from [python.org](https://www.python.org/downloads/)
- A Telegram API ID and API hash. Sign in at [my.telegram.org](https://my.telegram.org/apps),
  open "API development tools" and create an app. Any name will do.

## Run it

1. Download or clone this repository.
2. Double-click `Application.vbs`. The first run installs what the app needs, so it takes a few
   minutes and needs internet.
3. Enter your API ID and API hash, then your phone number with the country code (+91...).
4. Enter the code Telegram sends you, and your password if you use two-step verification.

You only do steps 3 and 4 once.

<img src="docs/sign-in.png" alt="Sign-in screen asking for a phone number" width="560">

## Forward messages

Pick the chats to forward from and the chats to forward to, then press **Start forwarding**. Only
chats you can post in are shown on the right. Forwarding runs while the window is open and stops
when you close it.

By default messages are sent as copies. Turn on **Show who wrote the message** to use a normal
Telegram forward with the author's name.

The app won't start if a chat is on both sides, because that would forward messages in a loop.

## Send a custom message

Open **Custom message**, write your text, pick the chats and press **Send message**. The app tells
you if any chat didn't get it.

<img src="docs/custom-message.png" alt="Writing one message to two groups" width="560">

## Keep your account safe

- Your login is saved in `%APPDATA%\TelegramMessageForwarder`. **Never share the
  `account.session` file.** Anyone who has it can use your Telegram account.
- Press **Log out** to end the login and delete that file. You can also end it from Telegram under
  Settings > Devices.
- Older versions kept the login in the app folder as `session_name.session`. Delete it if you
  still have one.
- Telegram can limit or ban accounts that send too much. The app sends one message a second and
  waits when Telegram asks, but that is not a guarantee. Only forward content you have the right
  to share, and read the [API terms](https://core.telegram.org/api/terms).

## If something goes wrong

The app shows the reason on screen, and details are in
`%APPDATA%\TelegramMessageForwarder\app.log`. If you're still stuck, open an issue, but don't
attach your session file or `settings.json`.

## Development

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pytest
python main.py
```

Run `build.bat` to make a single `.exe` in the `dist` folder.
