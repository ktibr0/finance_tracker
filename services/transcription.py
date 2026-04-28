"""Voice transcription service via external API."""

import logging
from typing import Optional

from aiohttp import ClientSession, ClientError

logger = logging.getLogger(__name__)


class TranscriptionService:
    """Service for transcribing voice messages via external API."""

    def __init__(self, service_url: str):
        self.service_url = service_url

    async def transcribe(self, file_path: str) -> Optional[str]:
        """
        Transcribe audio file via external service.

        Args:
            file_path: Path to the audio file

        Returns:
            Transcribed text or None if failed
        """
        try:
            async with ClientSession() as session:
                with open(file_path, 'rb') as audio_file:
                    data = {'file': audio_file}
                    async with session.post(self.service_url, data=data) as response:
                        if response.status == 200:
                            content_type = response.headers.get('Content-Type', '')
                            if 'application/json' in content_type:
                                result = await response.json()
                                return result.get('text', '').strip()
                            else:
                                text = await response.text()
                                return text.strip()
                        else:
                            error_text = await response.text()
                            logger.error(f"Transcription failed: {response.status} - {error_text}")
                            return None
        except ClientError as e:
            logger.error(f"Network error during transcription: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error during transcription: {e}")
            return None
