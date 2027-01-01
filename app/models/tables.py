
"""Database tables. Every business table belongs to a Store (multi-tenant SaaS)."""

from sqlalchemy.orm import Mapped, mapped_column
from datetime import date, datetime, timezone
from sqlalchemy import Date, DateTime, ForeignKey, String, Text, TypeDecorator, UniqueConstraint

from app.db import Base
from app.services import secrets_box

class EncryptedString(TypeDecorator):
    """A text column that is encrypted on the way in and decrypted on the way out.
    The rest of the code just sees normal strings."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else secrets_box.encrypt(value)

    def process_result_value(self, value, dialect):
        return None if value is None else secrets_box.decrypt(value)

class Account(Base):
    """A store owner who signs in to the SaaS."""

    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    suspended: Mapped[bool] = mapped_column(default=False)
    session_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    session_expires: Mapped[datetime | None] = mapped_column(nullable=True)


class Store(Base):
    """One seller / client of the SaaS. All per-store settings live here, not in .env."""

    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    business_description: Mapped[str] = mapped_column(String(200), default="an online store")
    default_country: Mapped[str] = mapped_column(String(2), default="PK")  # for phone parsing
    reply_language: Mapped[str] = mapped_column(String(20), default="english")
    currency: Mapped[str] = mapped_column(String(5), default="PKR")
    duplicate_window_minutes: Mapped[int] = mapped_column(default=30)
    whatsapp_phone_number_id: Mapped[str | None] = mapped_column(String(40), unique=True, nullable=True)
    whatsapp_access_token: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    confirmation_template: Mapped[str | None] = mapped_column(String(100), nullable=True)
    template_language: Mapped[str] = mapped_column(String(10), default="en")
    timezone_name: Mapped[str] = mapped_column(String(50), default="UTC")  # e.g. Asia/Karachi
    reminder_template: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reminder_hour: Mapped[int] = mapped_column(default=9)  # local hour after which reminders go out
    agent_key_hash: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    shopify_domain: Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True)
    shopify_webhook_secret: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    delivery_charge: Mapped[int | None] = mapped_column(nullable=True)  # added to WhatsApp orders
    postex_token: Mapped[str | None] = mapped_column(EncryptedString, nullable=True)
    postex_pickup_code: Mapped[str | None] = mapped_column(String(50), nullable=True)


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("store_id", "phone"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    phone: Mapped[str] = mapped_column(String(20), index=True)  # E.164, e.g. +923001234567


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))


class Variant(Base):
    __tablename__ = "variants"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    label: Mapped[str] = mapped_column(String(60))  # e.g. "Size 38 / Black" or "Large"
    stock: Mapped[int] = mapped_column(default=0)
    price: Mapped[int | None] = mapped_column(nullable=True)  # catalog price, used for WhatsApp orders
    shopify_variant_id: Mapped[int | None] = mapped_column(unique=True, nullable=True)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (UniqueConstraint("store_id", "source", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"), index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    status: Mapped[str] = mapped_column(String(20), default="New")
    source: Mapped[str] = mapped_column(String(20))  # shopify / whatsapp
    shipping_address: Mapped[str] = mapped_column(String(255))
    city: Mapped[str | None] = mapped_column(String(60), nullable=True)
    delivery_preference: Mapped[str | None] = mapped_column(String(100), nullable=True)
    cod_received: Mapped[int | None] = mapped_column(nullable=True)  # paid to us by the courier
    cod_amount: Mapped[int | None] = mapped_column(nullable=True)  # what the courier must collect
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    external_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    needs_attention: Mapped[bool] = mapped_column(default=False)
    bot_turns: Mapped[int] = mapped_column(default=0)
    customer_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    call_attempts: Mapped[int] = mapped_column(default=0)
    duplicate_of: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    stock_reserved: Mapped[bool] = mapped_column(default=False)
    tracking_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (UniqueConstraint("order_id", "variant_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    variant_id: Mapped[int] = mapped_column(ForeignKey("variants.id"))
    quantity: Mapped[int] = mapped_column(default=1)
    unit_price: Mapped[int] = mapped_column()  # whole currency units at the time of order


class StatusHistory(Base):
    """One row per status change: who changed it, when, and why."""

    __tablename__ = "status_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    from_status: Mapped[str] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    actor: Mapped[str] = mapped_column(String(50))  # "bot", "customer", "human:Ali"
    reason: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

class ProcessedMessage(Base):
    """WhatsApp message ids we already handled. Meta retries, so we must not handle one twice."""

    __tablename__ = "processed_messages"

    id: Mapped[str] = mapped_column(String(100), primary_key=True)  # Meta's message id (wamid...)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

class Message(Base):
    """WhatsApp log. status: in, service, template, manual (waiting), manual_sent."""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    phone: Mapped[str] = mapped_column(String(20), index=True)
    status: Mapped[str] = mapped_column(String(15))
    body: Mapped[str] = mapped_column(String(4096), default="")  # empty for incoming: we do not store it
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

class ChatDraft(Base):
    """An order being collected in a WhatsApp chat, one per customer."""

    __tablename__ = "chat_drafts"
    __table_args__ = (UniqueConstraint("store_id", "phone"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"), index=True)
    phone: Mapped[str] = mapped_column(String(20))
    data: Mapped[str] = mapped_column(String(1000), default="{}")
    turns: Mapped[int] = mapped_column(default=0)
    needs_human: Mapped[bool] = mapped_column(default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

class Shipment(Base):
    """One courier booking per order. state: booking, booked, failed, unknown."""

    __tablename__ = "shipments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)  # never two bookings
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id"), index=True)
    state: Mapped[str] = mapped_column(String(10))
    error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    last_status: Mapped[str | None] = mapped_column(String(20), nullable=True)  # from the courier
