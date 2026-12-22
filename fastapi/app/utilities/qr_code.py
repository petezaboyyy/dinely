import secrets

# Ambiguous characters (I, L, O, U, 0, 1) are left out so a code can be read
# aloud or copied off a screen without transcription errors.
JOIN_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"
JOIN_CODE_LENGTH = 8


def generate_qr_token() -> str:
    return secrets.token_urlsafe(32)


def generate_join_code() -> str:
    """Per-session secret for joining a table that is already occupied.

    The QR token is printed and therefore public, so it identifies a table but
    never authorises joining one. This code is what does. There is no rate
    limiting in front of the login route, so the code carries its own weight:
    30**8 is about 6.6e11 possibilities, and it dies at checkout.
    """
    return "".join(secrets.choice(JOIN_CODE_ALPHABET) for _ in range(JOIN_CODE_LENGTH))


def render_qr_png(data: str, size: int = 300) -> bytes:
    """Render a QR code for `data` as PNG bytes.

    The QR used to be rendered by api.qrserver.com, which meant every preview
    handed the table's printed qr_token to a third party in a query string,
    where it sat in that service's access logs beside the store's own origin.
    Anyone reading such a log holds the token. Rendering here keeps the token
    inside the origin that issued it. `qrcode` and Pillow are already
    dependencies, so this adds none.
    """
    import io

    import qrcode

    box_size = max(1, size // 33)
    image = qrcode.QRCode(box_size=box_size, border=2)
    image.add_data(data)
    image.make(fit=True)

    buffer = io.BytesIO()
    image.make_image(fill_color="black", back_color="white").save(buffer, format="PNG")
    return buffer.getvalue()
