from .ai_provider_error import AIProviderError, try_in_order


# tries a list of text providers in order and returns the first usable answer.
# Used where any text reply will do, e.g. PromptParser reading a typed message
class ProviderChain:
    def __init__(self, providers):
        self.__providers = list(providers)

    @property
    def providers(self):
        return list(self.__providers)

    def get_response(self, prompt: str) -> str:
        def ask(provider):
            response = provider.get_response(prompt)
            if not isinstance(response, str) or not response.strip():
                raise AIProviderError("empty response")
            return response

        response, errors = try_in_order(self.__providers, ask)
        if response is not None:
            return response
        if not errors:
            raise AIProviderError("No AI provider is configured.")
        raise AIProviderError("; ".join(errors))
