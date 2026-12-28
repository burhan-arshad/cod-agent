from typing import Protocol


class MessengerError(Exception):
    """A message could not be sent (network problem, Meta rejected it, ...)."""


class Messenger(Protocol):
    def send_text(self, phone: str, text: str) -> None: ...

    def send_template(self, phone: str, name: str, language: str, params: list[str]) -> None: ...


class FakeMessenger:
    """Stores messages in memory. Used for tests and the /dev routes."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.templates: list[dict] = []

    def send_buttons(self, phone: str, text: str, buttons: tuple[str, ...]) -> None:
        self.send_text(phone, text)
        
    def send_text(self, phone: str, text: str) -> None:
        self.sent.append((phone, text))

    def send_template(self, phone: str, name: str, language: str, params: list[str]) -> None:
        self.templates.append({"phone": phone, "name": name, "language": language, "params": params})
        self.sent.append((phone, f"[template {name}/{language}] " + " | ".join(params)))

dev_messenger = FakeMessenger()  # shared by /dev routes and DEV_FAKE_WHATSAPP