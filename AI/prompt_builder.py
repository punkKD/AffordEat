import json
from pathlib import Path
from typing import Any


class PromptBuilder:
    def __init__(self, template_path: Path):
        self.__template_path = template_path

    def build_prompt(self, user_information: dict[str, Any]) -> str:
        """Build an AI prompt using the template and user information."""

        # Read the prompt template
        prompt_template = self.__template_path.read_text(
            encoding="utf-8"
        )

        # Convert user information into JSON format
        user_data = json.dumps(
            user_information,
            ensure_ascii=True
        )

        # Insert user information into the template
        prompt = prompt_template.replace(
            "{{user_information}}",
            user_data
        )

        return prompt