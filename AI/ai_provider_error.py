class AIProviderError(Exception):
    """Raised when an AI provider request fails or returns unusable data."""


# the service itself is too busy (HTTP 503, e.g. Gemini at peak hours). Another API key
# for the same service won't help then, so the next service is tried instead. A
# rate limit (429) is per key, so a backup key does help with that
def is_overloaded(error) -> bool:
    text = str(error).lower()
    return any(sign in text for sign in ("503", "unavailable", "overloaded"))


# tries providers in order: on a failure, calls on_switch(failed name, next name) and
# moves on; when a service is overloaded, its other keys are skipped. `use` turns a
# provider into an answer or raises AIProviderError. Returns (answer, errors)
def try_in_order(providers, use, on_switch=None):
    errors, busy = [], set()
    remaining = list(providers)
    while remaining:
        provider = remaining.pop(0)
        if _service(provider) in busy:
            continue
        try:
            return use(provider), errors
        except AIProviderError as error:
            errors.append(f"{provider.name}: {error}")
            if is_overloaded(error):
                busy.add(_service(provider))
            upcoming = [p for p in remaining if _service(p) not in busy]
            if upcoming and on_switch is not None:
                on_switch(provider.name, upcoming[0].name)
    return None, errors


def _service(provider):
    return getattr(provider, "service", provider.name)
