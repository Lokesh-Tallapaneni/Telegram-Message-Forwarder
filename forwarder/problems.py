"""Turns exceptions into messages a user can act on."""

from telethon import errors

KNOWN = {
    errors.ApiIdInvalidError: "Telegram doesn't recognise that API ID and hash.",
    errors.PhoneNumberInvalidError: "That phone number isn't valid. Include the country code.",
    errors.PhoneCodeInvalidError: "That code is wrong. Check it and try again.",
    errors.PhoneCodeExpiredError: "That code has expired. Go back and ask for a new one.",
    errors.PasswordHashInvalidError: "That password is wrong.",
    errors.ChatWriteForbiddenError: "You aren't allowed to post in this chat.",
    errors.UserBannedInChannelError: "Telegram has limited this account from posting in groups.",
    errors.ChatForwardsRestrictedError: "This chat doesn't allow its messages to be forwarded.",
    errors.AuthKeyUnregisteredError: "This login has ended. Log out and sign in again.",
}


def describe(error: BaseException) -> str:
    # FloodWaitError and the known errors are all RPCErrors, so they come first.
    if isinstance(error, errors.SlowModeWaitError):
        return f"Slow mode is on. This chat accepts another message in {error.seconds} seconds."
    if isinstance(error, errors.FloodWaitError):
        return f"Telegram asked us to wait {error.seconds} seconds before trying again."
    for kind, text in KNOWN.items():
        if isinstance(error, kind):
            return text
    if isinstance(error, errors.RPCError):
        return f"Telegram refused the request: {error}"
    if isinstance(error, OSError):
        return "Couldn't reach Telegram. Check your internet connection."
    return f"Something went wrong: {error or type(error).__name__}"
