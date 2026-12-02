from google import genai
from google.genai import types
from google.genai.errors import APIError

from .ai_provider import AIProvider
from .ai_provider_error import AIProviderError


class GeminiProvider(AIProvider):
    def __init__(self, model_name: str, api_key: str, name: str = "Gemini"):
        super().__init__(model_name, api_key, name)
        self.__client = None   # created on first use, then reused

    def get_response(self, prompt: str) -> str:
        try:
            response = self.__get_client().models.generate_content(
                model=self.get_model_name(),
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
                ),
            )
            return response.text
        except APIError as error:
            raise AIProviderError(f"{self.name} request failed: {error}") from error

    def __get_client(self):
        if self.__client is None:
            self.__client = genai.Client(api_key=self.get_api_key())
        return self.__client
