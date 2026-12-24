"""Password helpers. Passwords are stored as hashes, never as plain text."""
from django.contrib.auth.hashers import check_password, identify_hasher, make_password
from django.utils.crypto import constant_time_compare


def is_hashed(value):
    try:
        identify_hasher(value)
        return True
    except ValueError:
        return False


def verify_password(account, raw_password):
    """Check a password. An old plain-text one is hashed after a correct login."""
    if not raw_password:
        return False
    if is_hashed(account.password):
        return check_password(raw_password, account.password)
    if not constant_time_compare(raw_password, account.password):
        return False
    account.password = make_password(raw_password)
    account.save(update_fields=["password"])
    return True


def find_account(model, email, raw_password):
    """Return the Customer or Admin with this email and password, or None."""
    for account in model.objects.filter(email=email):
        if verify_password(account, raw_password):
            return account
    return None
