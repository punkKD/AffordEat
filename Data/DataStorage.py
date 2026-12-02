from abc import ABC, abstractmethod

class DataStorage(ABC):
    def __init__(self, storage_type: str) -> None:
        self.storage_type = storage_type
    
    @abstractmethod
    def save_data(self, data):
        pass

    @abstractmethod
    def load_data(self):
        pass
    
    @abstractmethod
    def update_data(self, data):
        pass
    
    @abstractmethod
    def delete_data(self, data):
        pass