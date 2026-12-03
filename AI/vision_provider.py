from abc import ABC, abstractmethod


# interface for AI models that can read images.
# Separate from the text AI because not every model accepts images.
# A new model is one new subclass (or just an entry in ai_providers.toml),
# without changing IngredientImageScanner
class VisionProvider(ABC):
    # how the model writes bounding boxes, so the scanner asks for and reads them correctly:
    #   yxyx_1000   -> [ymin, xmin, ymax, xmax] on a 0-1000 scale (Gemini)
    #   xyxy_1000   -> [x1, y1, x2, y2] on a 0-1000 scale (Qwen3-VL)
    #   xyxy_pixels -> [x1, y1, x2, y2] in pixels of the image sent (Qwen2.5-VL)
    BOX_FORMATS = ("yxyx_1000", "xyxy_1000", "xyxy_pixels")

    def __init__(self, model_name, box_format="yxyx_1000"):
        self.model_name = model_name
        if box_format not in self.BOX_FORMATS:
            raise ValueError(
                f"box_format must be one of {', '.join(self.BOX_FORMATS)}, not '{box_format}'.")
        self.__box_format = box_format

    @property
    def model_name(self):
        return self.__model_name

    @model_name.setter
    def model_name(self, model_name):
        if not isinstance(model_name, str) or not model_name.strip():
            raise ValueError("Model name cannot be empty.")
        self.__model_name = model_name.strip()

    @property
    def box_format(self):
        return self.__box_format

    # sends the image and prompt to the model and returns its text reply
    # (named items with boxes, for Scan Items)
    @abstractmethod
    def analyse_image(self, image_bytes, mime_type, prompt):
        pass

    # the same, for any other JSON the prompt asks for (a recipe, a receipt). Models that
    # are told the shape of their answer (Gemini) override this to leave the boxes out
    def read_image(self, image_bytes, mime_type, prompt):
        return self.analyse_image(image_bytes, mime_type, prompt)


# one picture read by the first vision provider that answers (normally 1 AI call; the
# next provider is only tried when one fails). AIProviderError when none could
def ask_vision(providers, image_bytes, mime_type, prompt):
    from AI.ai_provider_error import AIProviderError
    errors = []
    for provider in providers:
        read = getattr(provider, "read_image", None) or provider.analyse_image
        try:
            return read(image_bytes, mime_type, prompt)
        except Exception as error:     # the next provider may work
            errors.append(f"{getattr(provider, 'model_name', 'AI')}: "
                          f"{str(error).split('{')[0].strip() or type(error).__name__}")
    raise AIProviderError("; ".join(errors) or "No image AI is set up.")
