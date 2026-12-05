class BotError(Exception):
    """An expected error whose message is safe to show to the user.

    Services raise this for validation problems (bad dates, missing permissions,
    double bookings...). Adapters catch it and reply with the message.
    """
