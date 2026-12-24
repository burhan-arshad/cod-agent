from typing import Protocol


class Messenger(Protocol):
    def send_text(self, phone: str, text: str) -> None: ...


class FakeMessenger:
    """Stores messages in memory. Later replaced by a real WhatsApp sender."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send_text(self, phone: str, text: str) -> None:
        self.sent.append((phone, text))