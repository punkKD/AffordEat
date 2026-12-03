import os
import queue
import threading
import time

from google import genai
from google.genai import types

from AI.vision_provider import VisionProvider


# reads images with Gemini, using the same google-genai package as ai_manager
class GeminiVisionProvider(VisionProvider):
    # temporary errors on Google's side get a second chance; others (bad key, bad image)
    # fail straight away. 429 = too many requests, 500 = server error,
    # 503 = model overloaded, 504 = Google's server ran out of time on the request
    RETRY_CODES = (429, 500, 503, 504)
    RETRY_REASONS = {429: "hit the rate limit", 500: "had a server error",
                     503: "is busy", 504: "took too long on Google's side"}
    RESPONSE_SCHEMA = {
        "type": "ARRAY",
        "items": {
            "type": "OBJECT",
            "properties": {
                "label": {"type": "STRING"},
                "box_2d": {
                    "type": "ARRAY",
                    "items": {"type": "INTEGER"},
                },
            },
            "required": ["label"],
        },
    }

    # attempts: how many chances this model gets.
    # timeout_seconds: how long to wait for each answer before giving up on that attempt.
    # Both can be changed in .env without touching the code.
    def __init__(self, api_key=None, model_name=None, attempts=None, timeout_seconds=None,
                 retry_delay_seconds=1.0):
        super().__init__(model_name or os.getenv("GEMINI_VISION_MODEL", "gemini-3.8-flash"))
        api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set.")
        self.__attempts = int(attempts or os.getenv("GEMINI_VISION_ATTEMPTS", 2))
        self.__timeout_seconds = float(timeout_seconds or os.getenv("GEMINI_VISION_TIMEOUT_SECONDS", 5))
        self.__retry_delay_seconds = retry_delay_seconds
        self.__client = genai.Client(api_key=api_key, http_options=self.__http_options())

    # turns off the SDK's own hidden retries (up to 4, with growing delays), so only the
    # attempts above happen. The SDK timeout is only a safety limit, kept at least 10 s longer
    # than our own per-try limit (and never under 30 s), so Gemini never cuts a request off
    # with a 504 before our timer does. Very short SDK timeouts can also fail with 500
    def __http_options(self):
        sdk_timeout_ms = int(max(30, self.__timeout_seconds + 10) * 1000)
        try:
            return types.HttpOptions(
                timeout=sdk_timeout_ms,
                retry_options=types.HttpRetryOptions(attempts=1),
            )
        except (AttributeError, TypeError):   # older google-genai without retry options
            return types.HttpOptions(timeout=sdk_timeout_ms)

    # settings for each photo request:
    # - max_output_tokens caps the answer, so a busy photo can't make the model write
    #   box after box for minutes (4096 tokens is plenty for the 30 items the prompt allows)
    # - thinking is turned down: box detection doesn't need long reasoning, and thinking
    #   time is the slowest part of the request. The setting differs by model generation,
    #   and using the wrong one is an error, so it is chosen from the model name
    def __request_config(self, boxes=True):
        settings = {
            "response_mime_type": "application/json",
            "max_output_tokens": 4096,
            "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True),
        }
        if boxes:
            settings["response_schema"] = self.RESPONSE_SCHEMA
        thinking = self.__thinking_config()
        if thinking is not None:
            settings["thinking_config"] = thinking
        return types.GenerateContentConfig(**settings)

    def __thinking_config(self):
        model = self.model_name.lower()
        try:
            if model.startswith("gemini-2.5-flash"):
                # Gemini 2.5 Flash and Flash-Lite: a budget of 0 turns thinking off
                return types.ThinkingConfig(thinking_budget=0)
            if model.startswith("gemini-3"):
                # Gemini 3 models use levels; "low" is the lowest every Gemini 3 Flash accepts
                return types.ThinkingConfig(thinking_level="low")
        except (AttributeError, TypeError, ValueError):
            pass   # older google-genai without these options: use the model's default
        return None   # other models (e.g. 2.5 Pro, where thinking can't be turned off)

    def analyse_image(self, image_bytes, mime_type, prompt):
        return self.__ask(image_bytes, mime_type, prompt, boxes=True)

    # JSON in whatever shape the prompt asks for (a recipe, a receipt), without boxes
    def read_image(self, image_bytes, mime_type, prompt):
        return self.__ask(image_bytes, mime_type, prompt, boxes=False)

    def __ask(self, image_bytes, mime_type, prompt, boxes):
        for attempt in range(1, self.__attempts + 1):
            try:
                response = self.__call_with_time_limit(image_bytes, mime_type, prompt, boxes)
                break
            except TimeoutError:
                reason = f"didn't answer within {self.__timeout_seconds:g} seconds"
            except Exception as error:
                code = getattr(error, "code", None)
                if code not in self.RETRY_CODES:
                    raise
                reason = self.RETRY_REASONS[code]

            if attempt == self.__attempts:
                raise TimeoutError(f"{reason} ({self.__attempts} attempts)")
            print(f"{self.model_name} {reason}, trying once more...", flush=True)
            time.sleep(self.__retry_delay_seconds)

        if not response.text or not response.text.strip():
            raise RuntimeError("Gemini returned an empty response.")
        return response.text

    # runs the request in a background thread and stops waiting after timeout_seconds.
    # A daemon thread is used so a slow request left running can't stop the app from exiting
    def __call_with_time_limit(self, image_bytes, mime_type, prompt, boxes=True):
        results = queue.Queue(maxsize=1)

        def request():
            try:
                results.put(("ok", self.__client.models.generate_content(
                    model=self.model_name,
                    contents=[
                        types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                        prompt,
                    ],
                    config=self.__request_config(boxes),
                )))
            except Exception as error:
                results.put(("error", error))

        threading.Thread(target=request, daemon=True).start()
        try:
            status, value = results.get(timeout=self.__timeout_seconds)
        except queue.Empty:
            raise TimeoutError from None
        if status == "error":
            raise value
        return value
