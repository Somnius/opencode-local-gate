def send(msg, channel):
    """Send msg through the given channel ("email" or "sms")."""
    return "%s:%s" % (channel, msg)
