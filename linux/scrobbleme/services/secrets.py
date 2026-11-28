# Зберігання секретів (API secret, ключ сесії last.fm) у системному сховищі паролів —
# KWallet у KDE, «Зв'язка ключів» (gnome-keyring) у GNOME — через стандарт Secret Service на D-Bus.
# Аналог DPAPI з Windows-версії (docs/decisions.md, D-5 і D-7).
# Використовується services/settings.py. Пароль last.fm сюди не потрапляє ніколи.
#
# Свій маленький клієнт замість python3-secretstorage: усе потрібне вміщається в кілька
# викликів D-Bus, а dbus-python і так потрібен для MPRIS. Транспорт — «plain»: дані йдуть
# лише локальною шиною сесії користувача, так само робить secret-tool.
from __future__ import annotations

import time

import dbus

BUS_NAME = "org.freedesktop.secrets"
SERVICE_PATH = "/org/freedesktop/secrets"
SERVICE_IFACE = "org.freedesktop.Secret.Service"
COLLECTION_IFACE = "org.freedesktop.Secret.Collection"
ITEM_IFACE = "org.freedesktop.Secret.Item"
PROMPT_IFACE = "org.freedesktop.Secret.Prompt"
PROPS_IFACE = "org.freedesktop.DBus.Properties"
APP_ATTR = "scrobbleme"
# Скільки чекаємо, поки користувач введе пароль від сховища, якщо воно заблоковане.
UNLOCK_WAIT = 60.0


class SecretStoreUnavailable(Exception):
    """Сховища паролів немає (наприклад, мінімальна сесія без KWallet/gnome-keyring)."""


class SecretStore:
    def __init__(self) -> None:
        try:
            self._bus = dbus.SessionBus()
            obj = self._bus.get_object(BUS_NAME, SERVICE_PATH)
            self._service = dbus.Interface(obj, SERVICE_IFACE)
            _, self._session = self._service.OpenSession("plain", dbus.String("", variant_level=1))
        except dbus.DBusException as e:
            raise SecretStoreUnavailable(str(e)) from e

    def get(self, key: str) -> str:
        try:
            unlocked, locked = self._service.SearchItems(self._attrs(key))
            items = list(unlocked)
            if not items and locked:
                items = self._unlock(list(locked))
            if not items:
                return ""
            secrets = self._service.GetSecrets(items, self._session)
            for _, (_, _, value, _) in secrets.items():
                return bytes(value).decode("utf-8")
            return ""
        except dbus.DBusException as e:
            raise SecretStoreUnavailable(str(e)) from e

    def set(self, key: str, value: str) -> None:
        try:
            if not value:
                unlocked, locked = self._service.SearchItems(self._attrs(key))
                for item in list(unlocked) + list(locked):
                    self._bus.get_object(BUS_NAME, item).Delete(dbus_interface=ITEM_IFACE)
                return
            collection = self._default_collection()
            props = {
                ITEM_IFACE + ".Label": dbus.String(f"ScrobbleMe: {key}"),
                ITEM_IFACE + ".Attributes": dbus.Dictionary(self._attrs(key), signature="ss"),
            }
            secret = dbus.Struct(
                (self._session, dbus.ByteArray(b""), dbus.ByteArray(value.encode("utf-8")), "text/plain"),
                signature="oayays",
            )
            item, prompt = dbus.Interface(collection, COLLECTION_IFACE).CreateItem(
                dbus.Dictionary(props, signature="sv"), secret, True
            )
            if str(prompt) != "/":
                self._run_prompt(prompt)
        except dbus.DBusException as e:
            raise SecretStoreUnavailable(str(e)) from e

    @staticmethod
    def _attrs(key: str) -> dict:
        return {"application": APP_ATTR, "key": key}

    def _default_collection(self):
        path = self._service.ReadAlias("default")
        if str(path) == "/":
            # Сховище ще ні разу не створювали — просимо службу створити його (з діалогом).
            props = dbus.Dictionary({"org.freedesktop.Secret.Collection.Label": "Login"}, signature="sv")
            path, prompt = self._service.CreateCollection(props, "default")
            if str(path) == "/":
                self._run_prompt(prompt)
                path = self._service.ReadAlias("default")
        collection = self._bus.get_object(BUS_NAME, path)
        if bool(collection.Get(COLLECTION_IFACE, "Locked", dbus_interface=PROPS_IFACE)):
            self._unlock([path])
        return collection

    def _unlock(self, paths: list) -> list:
        unlocked, prompt = self._service.Unlock(paths)
        if str(prompt) == "/":
            return list(unlocked)
        self._run_prompt(prompt)
        # Після діалогу повторюємо — тепер елементи мають бути розблоковані.
        unlocked, _ = self._service.Unlock(paths)
        return list(unlocked)

    def _run_prompt(self, prompt_path) -> None:
        """Показує системний діалог (пароль від сховища) і чекає, поки його закриють.
        Головного циклу D-Bus у нас немає, тому замість сигналу Completed стежимо,
        чи об'єкт діалогу ще існує."""
        prompt = self._bus.get_object(BUS_NAME, prompt_path)
        prompt.Prompt("", dbus_interface=PROMPT_IFACE)
        deadline = time.monotonic() + UNLOCK_WAIT
        while time.monotonic() < deadline:
            time.sleep(0.3)
            try:
                prompt.Introspect(dbus_interface="org.freedesktop.DBus.Introspectable")
            except dbus.DBusException:
                return  # діалог закрито — об'єкт зник
