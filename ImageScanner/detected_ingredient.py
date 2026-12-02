# one ingredient the image scanner found, with where it is in the photo (Kah Ding)
class DetectedIngredient:
    def __init__(self, name: str, boxes: list =None):
        self.__name = name.strip().lower()
        # each box is (left, top, right, bottom) in pixels on the scanned image.
        # A list, because the same ingredient can appear more than once (e.g. 3 tomatoes)
        self.__boxes = list(boxes or [])

    @property
    def name(self):
        return self.__name

    @property
    def boxes(self):
        return list(self.__boxes)

    def add_box(self, box):
        self.__boxes.append(box)
