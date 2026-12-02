import os

from PIL import ImageDraw, ImageFont


# draws a numbered box around each detected ingredient and saves a copy of the
# photo, so the user can check what the AI found (Kah Ding).
# The numbers match the list the user confirms in PantryIO.add_scanned_items
# and in the GUI's DetectedItemsCard; colour_for() gives the same colour to both
class ImageAnnotator:
    COLOURS = ["#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4",
               "#42d4f4", "#f032e6", "#9a6324", "#469990", "#808000"]

    def __init__(self, output_dir: str):
        self.__output_dir = output_dir

    @property
    def output_dir(self) -> str:
        return self.__output_dir

    # the box colour of the item numbered `number` (1, 2, 3 ...), so a list can match it
    @classmethod
    def colour_for(cls, number: int) -> str:
        return cls.COLOURS[(number - 1) % len(cls.COLOURS)]

    # draws the boxes and saves the copy in output_dir. Returns the saved path
    def draw(self, image, detections, original_path) -> str:
        return self.save(self.annotate(image, detections), original_path)

    # saves an annotated picture as <photo name>_detected.jpg in output_dir
    # (overwriting an older one). Raises OSError if the folder can't be written
    def save(self, annotated, original_path) -> str:
        os.makedirs(self.__output_dir, exist_ok=True)
        name = os.path.splitext(os.path.basename(original_path))[0]
        output_path = os.path.join(self.__output_dir, f"{name}_detected.jpg")
        annotated.save(output_path, "JPEG", quality=90)
        return output_path

    # returns a copy of the photo with a numbered box round each detection.
    # image: the PIL image the scanner sent to the AI (already rotated and resized),
    # so the boxes line up
    def annotate(self, image, detections):
        annotated = image.copy()
        draw = ImageDraw.Draw(annotated)
        line_width = max(2, annotated.width // 300)
        font = self.__load_font(max(14, annotated.width // 40))

        for number, detection in enumerate(detections, start=1):
            colour = self.colour_for(number)
            label = f"{number}. {detection.name}"
            for left, top, right, bottom in detection.boxes:
                draw.rectangle((left, top, right, bottom), outline=colour, width=line_width)
                # label sits just above the box, or inside it if the box touches the top edge
                text_box = draw.textbbox((0, 0), label, font=font)
                text_width = text_box[2] - text_box[0] + 8
                text_height = text_box[3] - text_box[1] + 6
                label_top = top - text_height if top - text_height >= 0 else top
                draw.rectangle((left, label_top, left + text_width, label_top + text_height),
                               fill=colour)
                draw.text((left + 4, label_top + 2), label, fill="white", font=font)

        return annotated

    # a scalable font if one is installed, otherwise Pillow's built-in font
    @staticmethod
    def __load_font(size):
        for font_name in ("arial.ttf", "DejaVuSans.ttf", "Arial.ttf"):
            try:
                return ImageFont.truetype(font_name, size)
            except OSError:
                continue
        return ImageFont.load_default()
