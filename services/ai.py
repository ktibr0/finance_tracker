"""AI service for extracting expense info from text via Ollama."""

import json
import logging
from typing import List, Optional, Dict, Any

from ollama import AsyncClient

logger = logging.getLogger(__name__)


class AIProcessor:
    """Service for processing expense text with AI via Ollama."""

    def __init__(self, base_url: str, model: str):
        self.client = AsyncClient(host=base_url)
        self.model = model

    def _build_prompt(self, categories: List[str]) -> str:
        """Build the prompt template for expense extraction."""
        categories_str = '", "'.join(categories)
        return f"""Ты - ассистент для извлечения информации о расходах.
Извлеки информацию из описания и верни ТОЛЬКО валидный JSON.

Ввод: "{{user_input}}"

Категории: ["{categories_str}"]

Верни JSON с такой структурой:
{{
    "amount": <сумма числом, float>,
    "category": <одна из категорий>,
    "description": <краткое описание>
}}

Правила:
- Сумма: извлеки числовое значение
- Если категория не ясна - используй "Другие"
- Верни ТОЛЬКО JSON, без лишнего текста

Примеры:
Ввод: "Потратил 500 рублей на шаурму"
Вывод: {{"amount": 500, "category": "Еда", "description": "Шаурма"}}
Ввод: "2500 на проездной"
Вывод: {{"amount": 2500, "category": "Транспорт", "description": "Проездной"}}
"""

    async def extract_expense(
        self, user_input: str, categories: List[str]
    ) -> Optional[Dict[str, Any]]:
        """
        Extract expense information from user input using AI.

        Args:
            user_input: Raw text input from user
            categories: List of available categories

        Returns:
            Dictionary with amount, category, description or None if failed
        """
        logger.debug(f"Processing expense with categories: {categories}")

        try:
            prompt = self._build_prompt(categories).replace("{user_input}", user_input)

            response = await self.client.chat(
                model=self.model,
                messages=[{'role': 'user', 'content': prompt}],
                options={'temperature': 0.1},
                think=False
            )

            response_text = response['message']['content'].strip()
            logger.debug(f"AI response: {response_text}")

            # Try to extract JSON from response
            if '```json' in response_text:
                json_start = response_text.find('```json') + 7
                json_end = response_text.find('```', json_start)
                response_text = response_text[json_start:json_end].strip()
            elif '```' in response_text:
                json_start = response_text.find('```') + 3
                json_end = response_text.find('```', json_start)
                response_text = response_text[json_start:json_end].strip()

            # Parse JSON
            result = json.loads(response_text)

            # Validate result
            if not all(key in result for key in ['amount', 'category', 'description']):
                logger.error(f"Invalid AI response structure: {result}")
                return None

            # Validate category
            if result['category'] not in categories:
                logger.warning(f"Unknown category '{result['category']}' not in {categories}")
                if 'Другие' in categories:
                    result['category'] = 'Другие'
                    logger.info(f"Using fallback category: Другие")
                elif categories:
                    result['category'] = categories[0]
                    logger.info(f"Using fallback category: {categories[0]}")
                else:
                    logger.error("No categories available for user")
                    return None

            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse AI response as JSON: {e}")
            logger.error(f"Response text: {response_text}")
            return None
        except Exception as e:
            logger.error(f"Error during AI processing: {e}")
            return None
