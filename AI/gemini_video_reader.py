import os
import queue
import threading

from google import genai
from google.genai import types

from AI.ai_provider_error import AIProviderError

DEFAULT_MODEL = "gemini-3.8-flash"


# Gemini watches a public YouTube video (picture and sound) and answers a prompt about it.
# Google reads the video itself from YouTube, through Gemini's official YouTube-link
# input: the app never downloads it. One request = 1 AI call, but a big one: a video
# costs roughly 100 tokens a second at low resolution (a 10-minute video ~60,000 tokens),
# so the user always chooses it. Private and age-restricted videos can't be read.
class GeminiVideoReader:
    RETRY_ON_NEXT_KEY = (429, 500, 503, 504)   # rate limit or busy: try the backup key

    # api_keys: GEMINI_API_KEY first, then backup keys
    def __init__(self, api_keys, model_name=None, timeout_seconds=None):
        self.__keys = [key for key in api_keys if key]
        if not self.__keys:
            raise RuntimeError("GEMINI_API_KEY is not set.")
        self.model_name = (model_name or os.getenv("GEMINI_VIDEO_MODEL")
                           or os.getenv("GEMINI_VISION_MODEL") or DEFAULT_MODEL)
        self.__timeout = float(timeout_seconds or os.getenv("GEMINI_VIDEO_TIMEOUT_SECONDS", 240))

    def read(self, video_url: str, prompt: str) -> str:
        errors = []
        for number, key in enumerate(self.__keys, start=1):
            try:
                return self.__ask(key, video_url, prompt)
            except TimeoutError:
                raise AIProviderError(f"Gemini didn't finish watching within "
                                      f"{self.__timeout:g} seconds. Try a shorter video.") from None
            except Exception as error:
                code = getattr(error, "code", None)
                errors.append(_short(error))
                if code not in self.RETRY_ON_NEXT_KEY or number == len(self.__keys):
                    break
        raise AIProviderError("; ".join(errors))

    def __ask(self, key, video_url, prompt):
        client = genai.Client(api_key=key, http_options=types.HttpOptions(
            timeout=int((self.__timeout + 10) * 1000)))
        results = queue.Queue(maxsize=1)

        def request():
            try:
                results.put(("ok", client.models.generate_content(
                    model=self.model_name,
                    contents=[types.Part(file_data=types.FileData(file_uri=video_url)), prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        media_resolution=types.MediaResolution.MEDIA_RESOLUTION_LOW,
                        max_output_tokens=8192,
                        automatic_function_calling=types.AutomaticFunctionCallingConfig(
                            disable=True)))))
            except Exception as error:
                results.put(("error", error))

        threading.Thread(target=request, daemon=True).start()
        try:
            status, value = results.get(timeout=self.__timeout)
        except queue.Empty:
            raise TimeoutError from None
        if status == "error":
            raise value
        if not value.text or not value.text.strip():
            raise AIProviderError("Gemini returned an empty answer.")
        return value.text


def _short(error):
    code = getattr(error, "code", None)
    if code == 429:
        return "Gemini's rate limit was reached (429), try again later"
    if code in (500, 503, 504):
        return f"Gemini is busy ({code}), try again in a minute"
    if code in (400, 403, 404):
        return ("Gemini couldn't open that video. It must be public (not private or "
                "age-restricted)")
    return str(error).split("{")[0].strip() or type(error).__name__
