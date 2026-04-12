from __future__ import annotations

from foodeals.models import RawSourceDocument

from ..base import BaseChainParser


class GenericKeywordParser(BaseChainParser):
    def __init__(
        self,
        *,
        chain_slug: str,
        chain_name: str,
        class_keywords: list[str],
        default_channels: list[str] | None = None,
        blocked_title_tokens: list[str] | None = None,
    ) -> None:
        self.chain_slug = chain_slug
        self.chain_name = chain_name
        self.class_keywords = class_keywords
        self.default_channels = default_channels or []
        self.blocked_title_tokens = blocked_title_tokens or []

    def parse_document(self, document: RawSourceDocument):
        soup = self.make_soup(document.body)
        return self.extract_keyword_cards(
            soup=soup,
            document=document,
            class_keywords=self.class_keywords,
            default_channels=self.default_channels,
            blocked_title_tokens=self.blocked_title_tokens,
        )
