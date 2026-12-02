import base64
import time

from openai import (APIConnectionError, APITimeoutError, InternalServerError, OpenAI,
                    RateLimitError)

from AI.vision_provider import VisionProvider


# reads images with any OpenAI-compatible vision model, e.g. Qwen-VL or Llama 4 on
# OpenRouter / Together / Groq, or a local Ollama server (qwen2.5vl, llama3.2-vision)
class OpenAICompatibleVisionProvider(VisionProvider):
    # temporary problems on the server's side get another attempt; others fail straight away
    RETRY_ERRORS = (APIConnectionError, APITimeoutError, InternalServerError, RateLimitError)

    def __init__(self, model_name, api_key, *, base_url, name=None, box_format="xyxy_1000",
                 attempts=2, timeout_seconds=60.0, retry_delay_seconds=1.0,
                 extra_headers=None, client=None):
        super().__init__(model_name, box_format)
        self.__name = name or model_name
        self.__api_key = api_key
        self.__base_url = base_url
        self.__attempts = max(1, int(attempts))
        self.__timeout_seconds = float(timeout_seconds)
        self.__retry_delay_seconds = retry_delay_seconds
        self.__extra_headers = dict(extra_headers or {})
        self.__client = client

    @property
    def name(self):
        return self.__name

    def analyse_image(self, image_bytes, mime_type, prompt):
        image_url = f"data:{mime_type};base64,{base64.b64encode(image_bytes).decode('ascii')}"
        messages = [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": image_url}},
        ]}]

        for attempt in range(1, self.__attempts + 1):
            try:
                response = self.__get_client().chat.completions.create(
                    model=self.model_name, messages=messages, max_tokens=4096)
                break
            except self.RETRY_ERRORS as error:
                if attempt == self.__attempts:
                    if isinstance(error, APITimeoutError):
                        raise TimeoutError(
                            f"didn't answer within {self.__timeout_seconds:g} seconds "
                            f"({self.__attempts} attempts)") from error
                    raise
                print(f"{self.__name} is busy, trying once more...", flush=True)
                time.sleep(self.__retry_delay_seconds)

        text = response.choices[0].message.content if response.choices else None
        if not text or not text.strip():
            raise RuntimeError(f"{self.__name} returned an empty response.")
        return text

    def __get_client(self):
        if self.__client is None:
            self.__client = OpenAI(
                api_key=self.__api_key,
                base_url=self.__base_url,
                timeout=self.__timeout_seconds,
                max_retries=0,
                default_headers=self.__extra_headers or None,
            )
        return self.__client
