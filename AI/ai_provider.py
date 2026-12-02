from abc import ABC, abstractmethod


# interface for text AI models used for meal planning and reading typed messages.
# Any provider (OpenRouter, Groq, Gemini, a local Ollama server, ...) is one subclass,
# so AIManager never needs to know which one it is talking to
class AIProvider(ABC):
    def __init__(self, model_name: str, api_key: str, name: str | None = None):
        self.__model_name = model_name
        self.__api_key = api_key
        self.__name = name or model_name
        # the service behind it, e.g. "Gemini" for "Gemini (key 2)": when a service is
        # overloaded, its other keys are skipped
        self.service = self.__name

    @abstractmethod
    def get_response(self, prompt: str) -> str:
        """Generate a response from the AI model."""

    @property
    def name(self) -> str:
        """A readable name for messages, e.g. "OpenRouter"."""
        return self.__name

    def get_model_name(self) -> str:
        """Return the name of the AI model."""
        return self.__model_name

    def get_api_key(self) -> str:
        """Return the API key for the AI model."""
        return self.__api_key
