from abc import ABC, abstractmethod

# Interface for the business rules that decide what goes on the grocery list (Jerry)
class GroceryRule(ABC):
    @abstractmethod
    def apply(self, ingredients, request):
        pass
