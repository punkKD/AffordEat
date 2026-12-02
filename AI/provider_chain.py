from .ai_provider_error import AIProviderError


# tries a list of text providers in order and returns the first usable answer.
# Used where any text reply will do, e.g. PromptParser reading a typed message
class ProviderChain:
    def __init__(self, providers):
        self.__providers = list(providers)

    @property
    def providers(self):
        return list(self.__providers)

    def get_response(self, prompt: str) -> str:
        errors = []
        for provider in self.__providers:
            try:
                response = provider.get_response(prompt)
            except AIProviderError as error:
                errors.append(f"{provider.name}: {error}")
                continue
            if isinstance(response, str) and response.strip():
                return response
            errors.append(f"{provider.name}: empty response")
        if not errors:
            raise AIProviderError("No AI provider is configured.")
        raise AIProviderError("; ".join(errors))
