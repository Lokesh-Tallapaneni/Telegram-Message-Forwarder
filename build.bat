@echo off
rem Builds dist\TelegramMessageForwarder.exe. Install requirements-dev.txt first.
flet pack main.py --name TelegramMessageForwarder --product-name "Telegram Message Forwarder" --yes
