"""QR code generation service for student ID cards."""
import io
import uuid
import base64
import qrcode


def generate_qr_token():
    """Generate a short, unique uppercase QR token for a student."""
    return f"QR-{uuid.uuid4().hex[:16].upper()}"


def generate_qr_png_bytes(data, box_size=6, border=2):
    """Render a QR code string to PNG bytes."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf.getvalue()


def generate_qr_data_uri(data, box_size=5, border=2):
    """Return a base64 PNG data URI for embedding directly inside HTML/print cards."""
    png_bytes = generate_qr_png_bytes(data, box_size=box_size, border=border)
    encoded = base64.b64encode(png_bytes).decode("ascii")
    return f"data:image/png;base64,{encoded}"
