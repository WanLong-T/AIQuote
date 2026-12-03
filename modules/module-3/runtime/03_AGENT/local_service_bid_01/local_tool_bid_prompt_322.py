"""File-based prompt loader adapted from BidPilot (MIT); see THIRD_PARTY_NOTICES.md."""
from pathlib import Path


PROMPTS_ROOT = Path(__file__).parent / 'local_data_bid_prompts_322'


class PromptLoader:
    """Load editable, versioned prompts without changing the composition code."""

    def load(self, name: str, version: str = 'v1') -> str:
        path = PROMPTS_ROOT / f'{name}_{version}.txt'
        return path.read_text(encoding='utf-8')
