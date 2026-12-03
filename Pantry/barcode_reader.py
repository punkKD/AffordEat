import io

# Reads the barcode numbers in a photo, on this computer (no AI), with zxing-cpp
# (pip install zxing-cpp; in requirements.txt). Without it, a barcode can still be typed
# in, and phones that can read barcodes themselves (Android's Chrome) still scan live.

try:
    import zxingcpp
except ImportError:          # not installed: photos of barcodes can't be read
    zxingcpp = None

# product barcodes only: EAN-13, EAN-8, UPC-A and UPC-E
_FORMATS = ("EAN13", "EAN8", "UPCA", "UPCE")


def available() -> bool:
    return zxingcpp is not None


# the barcode numbers found in a photo (bytes or a PIL image), most likely first; [] when
# there are none. Raises RuntimeError when the reader isn't installed
def read_barcodes(photo) -> list[str]:
    if zxingcpp is None:
        raise RuntimeError("Reading barcodes from photos needs zxing-cpp on the server "
                           "(pip install zxing-cpp). You can type the number instead.")
    from PIL import Image, ImageOps
    image = photo if isinstance(photo, Image.Image) else Image.open(io.BytesIO(photo))
    image = ImageOps.exif_transpose(image).convert("L")
    formats = None
    for name in _FORMATS:
        fmt = getattr(zxingcpp.BarcodeFormat, name, None)
        if fmt is not None:
            formats = fmt if formats is None else formats | fmt
    try:
        results = zxingcpp.read_barcodes(image, formats=formats)
    except (TypeError, ValueError):          # another version of zxing-cpp: every format
        results = zxingcpp.read_barcodes(image)
    found = []
    for result in results:
        text = "".join(ch for ch in result.text if ch.isdigit())
        if text and text not in found:
            found.append(text)
    return found
