from openai import OpenAI, OpenAIError

from .ai_provider import AIProvider
from .ai_provider_error import AIProviderError


# talks to any service that speaks the OpenAI API: OpenRouter, Groq, Together, Cerebras,
# DeepSeek, Mistral, OpenAI itself, or a local Ollama / LM Studio server.
# Which one is decided by base_url and the model name in ai_providers.toml
class OpenAICompatibleProvider(AIProvider):
    APIS = ("chat", "responses")

    # api: "chat" (Chat Completions, supported everywhere) or "responses"
    #      (Responses API, needed for server-side tools such as Groq's browser_search)
    # tools: server-side tools for the Responses API, e.g. [{"type": "browser_search"}]
    # json_mode: ask the server to return a JSON object (Chat Completions only)
    def __init__(self, model_name: str, api_key: str, *, base_url: str, name: str | None = None,
                 api: str = "chat", tools: list | None = None, json_mode: bool = False,
                 timeout_seconds: float = 60.0, extra_headers: dict | None = None,
                 client=None):
        super().__init__(model_name, api_key, name)
        if api not in self.APIS:
            raise ValueError(f"api must be one of {', '.join(self.APIS)}, not '{api}'.")
        if tools and api != "responses":
            raise ValueError("Server-side tools need api = \"responses\".")
        self.__base_url = base_url
        self.__api = api
        self.__tools = list(tools or [])
        self.__json_mode = json_mode
        self.__timeout_seconds = float(timeout_seconds)
        self.__extra_headers = dict(extra_headers or {})
        self.__client = client   # created on first use, then reused for every request

    @property
    def base_url(self) -> str:
        return self.__base_url

    def get_response(self, prompt: str) -> str:
        try:
            if self.__api == "responses":
                text = self.__ask_responses(prompt)
            else:
                text = self.__ask_chat(prompt)
        except OpenAIError as error:
            raise AIProviderError(f"{self.name} request failed: {error}") from error
        return text if isinstance(text, str) else ""

    def __ask_chat(self, prompt):
        settings = {
            "model": self.get_model_name(),
            "messages": [{"role": "user", "content": prompt}],
        }
        if self.__json_mode:
            settings["response_format"] = {"type": "json_object"}
        response = self.__get_client().chat.completions.create(**settings)
        if not response.choices:
            return ""
        return response.choices[0].message.content

    def __ask_responses(self, prompt):
        settings = {"model": self.get_model_name(), "input": prompt}
        if self.__tools:
            settings["tools"] = self.__tools
        return self.__get_client().responses.create(**settings).output_text

    def __get_client(self):
        if self.__client is None:
            self.__client = OpenAI(
                api_key=self.get_api_key(),
                base_url=self.__base_url,
                timeout=self.__timeout_seconds,
                max_retries=0,   # AIManager falls back to the next provider instead
                default_headers=self.__extra_headers or None,
            )
        return self.__client
