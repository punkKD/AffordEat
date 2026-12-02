import io
import json
import os

from PIL import Image, ImageOps, UnidentifiedImageError   # to prepare the photo

from ImageScanner.detected_ingredient import DetectedIngredient
from Pantry.ingredient_name_matcher import IngredientNameMatcher


# reads a photo and returns the ingredients the AI can see, with where they are (Kah Ding)
# the user must confirm the result before it goes into the pantry
class IngredientImageScanner:
    SUPPORTED_FORMATS = [".jpg", ".jpeg", ".png", ".webp"]
    MAX_SIDE_PIXELS = 1600   # big phone photos are shrunk before sending: faster and cheaper

    # asks for a box around each item as well as its name. Each model family is trained on
    # its own box layout, so the box line matches the provider's box_format
    PROMPT_TEMPLATE = (
        "Detect every food ingredient or grocery item visible in this image.\n"
        "Respond ONLY with a JSON array. Each element must be an object with:\n"
        '  "label": a short, lowercase, generic name (no brands), e.g. "eggs", "spinach"\n'
        "  {box_line}\n"
        "If loose items of the same food appear more than once, give each one its own element.\n"
        "A bag, net or box holding the same food counts as ONE element; do not box each piece inside.\n"
        "Return at most 30 elements in total.\n"
        "If there is no food, respond with []."
    )
    BOX_LINES = {
        "yxyx_1000": '"box_2d": the bounding box as [ymin, xmin, ymax, xmax] normalized to 0-1000',
        "xyxy_1000": '"bbox_2d": the bounding box as [x1, y1, x2, y2] normalized to 0-1000',
        "xyxy_pixels": '"bbox_2d": the bounding box as [x1, y1, x2, y2] in pixels '
                       "of this {width}x{height} image",
    }
    PROMPT = PROMPT_TEMPLATE.format(box_line=BOX_LINES["yxyx_1000"])   # Gemini's layout

    def __init__(self, providers, max_file_size_mb=20.0):   # phone photos are often over 5 MB
        if not providers:
            raise ValueError("At least one VisionProvider is required.")
        self.__providers = list(providers)  # tried in order
        self.max_file_size_mb = max_file_size_mb
        self.__last_image = None

    @property
    def supported_formats(self):
        return list(self.SUPPORTED_FORMATS)

    @property
    def max_file_size_mb(self):
        return self.__max_file_size_mb

    @max_file_size_mb.setter
    def max_file_size_mb(self, size):
        size = float(size)
        if size <= 0:
            raise ValueError("Max file size must be more than 0.")
        self.__max_file_size_mb = size

    # the exact image sent to the AI, so ImageAnnotator draws boxes in the right place
    @property
    def last_image(self):
        return self.__last_image

    # returns a DetectedIngredient (name + boxes) for each food found in the photo
    def scan(self, image_path):
        image_path = self.clean_path(image_path)
        self.__check_file(image_path)
        image, image_bytes = self.__prepare_image(image_path)
        self.__last_image = image

        errors = []
        for provider in self.__providers:
            box_format = getattr(provider, "box_format", "yxyx_1000")
            try:
                prompt = self.prompt_for(box_format, image.width, image.height)
                raw = provider.analyse_image(image_bytes, "image/jpeg", prompt)
                return self.__parse(raw, image.width, image.height, box_format)
            except Exception as error:
                errors.append(f"{provider.model_name}: {self.__short_error(error)}")
        raise RuntimeError("Image scan failed. " + "; ".join(errors))

    # the detection prompt for a provider that writes boxes in box_format
    @classmethod
    def prompt_for(cls, box_format, width, height):
        if box_format not in cls.BOX_LINES:
            raise ValueError(f"Unknown box format '{box_format}'.")
        box_line = cls.BOX_LINES[box_format].format(width=width, height=height)
        return cls.PROMPT_TEMPLATE.format(box_line=box_line)

    # dragging a file into a terminal pastes its path, sometimes wrapped in quotes
    # ('...' or "...") or, in PowerShell, starting with "& ". This removes all of those
    @staticmethod
    def clean_path(image_path):
        image_path = image_path.strip()
        if image_path.startswith("& "):
            image_path = image_path[2:].strip()
        return image_path.strip("'\"")

    def __check_file(self, image_path):
        if not os.path.isfile(image_path):
            raise FileNotFoundError(f"No file found at '{image_path}'.")
        extension = os.path.splitext(image_path)[1].lower()
        if extension not in self.SUPPORTED_FORMATS:
            raise ValueError(
                f"Unsupported format '{extension}'. Use: {', '.join(self.SUPPORTED_FORMATS)}")
        size_mb = os.path.getsize(image_path) / (1024 * 1024)
        if size_mb > self.__max_file_size_mb:
            raise ValueError(
                f"Image is {size_mb:.1f} MB; the limit is {self.__max_file_size_mb:g} MB.")

    # turns the photo upright (phones save rotation separately), shrinks it, and
    # converts it to JPEG. The AI and ImageAnnotator then use the same picture, so boxes line up
    def __prepare_image(self, image_path):
        try:
            with Image.open(image_path) as opened:
                image = ImageOps.exif_transpose(opened).convert("RGB")
        except Image.DecompressionBombError:
            # Pillow refuses images with extremely many pixels, to protect memory
            raise ValueError("The image has too many pixels to process. Please use a smaller photo.") from None
        except (UnidentifiedImageError, OSError):
            raise ValueError("The file could not be opened as an image.") from None
        image.thumbnail((self.MAX_SIDE_PIXELS, self.MAX_SIDE_PIXELS))
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=90)
        return image, buffer.getvalue()

    # reads the AI's JSON into DetectedIngredient objects, converting each box into
    # pixels. Items with a missing or broken box are kept, just without a box: they are
    # listed for the user but can't be drawn on the photo
    @classmethod
    def __parse(cls, raw, width, height, box_format="yxyx_1000"):
        cleaned = raw.replace("```json", "").replace("```", "").strip()
        data = json.loads(cleaned)  # raises ValueError, caught in scan()
        if not isinstance(data, list):
            raise ValueError("Expected a JSON list of ingredients.")

        # normalised name -> DetectedIngredient, so repeats ("egg", "eggs") share one entry
        detections = {}
        for item in data:
            if isinstance(item, str):          # in case the model only gives names
                item = {"label": item}
            if not isinstance(item, dict) or not isinstance(item.get("label"), str):
                continue
            name = item["label"].strip().lower()
            if not name:
                continue
            detection = detections.setdefault(IngredientNameMatcher.normalise(name),
                                              DetectedIngredient(name))

            box = cls.__to_fractions(item.get("box_2d", item.get("bbox_2d")),
                                     width, height, box_format)
            if box is not None:
                xmin, ymin, xmax, ymax = box
                detection.add_box((round(xmin * width), round(ymin * height),
                                   round(xmax * width), round(ymax * height)))
        return list(detections.values())

    # turns a model's box into (xmin, ymin, xmax, ymax) as fractions of the image,
    # or None if the box is missing or broken
    @staticmethod
    def __to_fractions(box, width, height, box_format):
        if not (isinstance(box, list) and len(box) == 4
                and all(isinstance(value, (int, float)) and not isinstance(value, bool)
                        for value in box)):
            return None
        if box_format == "yxyx_1000":
            ymin, xmin, ymax, xmax = box
        else:
            xmin, ymin, xmax, ymax = box

        if box_format == "xyxy_pixels":
            xmin, xmax = xmin / width, xmax / width
            ymin, ymax = ymin / height, ymax / height
        else:
            # sometimes the model answers on a 0-1 scale instead of 0-1000
            scale = 1 if max(box) <= 1 else 1000
            xmin, ymin, xmax, ymax = (value / scale for value in (xmin, ymin, xmax, ymax))

        xmin, ymin, xmax, ymax = (min(max(value, 0), 1) for value in (xmin, ymin, xmax, ymax))
        if xmax <= xmin or ymax <= ymin:
            return None
        return xmin, ymin, xmax, ymax

    # the raw 503 message is a long dict; keep just the useful part
    @staticmethod
    def __short_error(error):
        code = getattr(error, "code", None)
        if isinstance(error, TimeoutError):
            return str(error)
        if code == 503:
            return "busy (503), try again in a minute"
        if code == 504:
            return "took too long on Google's side (504), try again in a minute"
        if code == 500:
            return "Google server error (500), try again in a minute"
        if code == 429:
            return "rate limit reached (429)"
        return str(error).split("{")[0].strip() or type(error).__name__
