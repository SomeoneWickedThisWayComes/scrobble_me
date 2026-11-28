# Вікно налаштувань: ключі last.fm API, вхід (auth.getMobileSession), вихід, автозапуск.
# Змінює AppSettings лише після успішного входу або натискання «Зберегти»;
# ui/app.py підхоплює зміни через сигнал applied. Вхід іде в робочому потоці, щоб вікно не зависало.
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox, QDialogButtonBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QVBoxLayout, QWidget,
)

from ..core.lastfm import LastFmClient, LastFmError
from ..services import autostart, log
from ..services.secrets import SecretStoreUnavailable
from ..services.settings import AppSettings
from .worker import Worker

API_CREATE_URL = "https://www.last.fm/api/account/create"


class SettingsWindow(QWidget):
    applied = Signal()

    def __init__(self, settings: AppSettings, worker: Worker, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.Window)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("ScrobbleMe — налаштування")
        self.setMinimumWidth(440)
        self._settings = settings
        self._worker = worker
        # Сесія, отримана в цьому вікні, але ще не збережена (до «Зберегти» або входу).
        self._user_name = settings.user_name
        self._session_key = settings.session_key

        # --- Ключ API ---
        api = QGroupBox("Ключ API last.fm")
        hint = QLabel(
            "last.fm вимагає власний ключ для кожного застосунку. Створіть його один раз на "
            f'<a href="{API_CREATE_URL}">last.fm/api/account/create</a> '
            "(Callback URL лишіть порожнім) і скопіюйте сюди."
        )
        hint.setWordWrap(True)
        hint.setOpenExternalLinks(True)
        self._api_key = QLineEdit(settings.api_key)
        self._api_secret = QLineEdit(settings.api_secret)
        self._api_secret.setEchoMode(QLineEdit.Password)
        af = QFormLayout(api)
        af.addRow(hint)
        af.addRow("API key:", self._api_key)
        af.addRow("Shared secret:", self._api_secret)

        # --- Обліковий запис ---
        acc = QGroupBox("Обліковий запис last.fm")
        self._state = QLabel()
        self._user = QLineEdit(settings.user_name)
        self._password = QLineEdit()
        self._password.setEchoMode(QLineEdit.Password)
        self._password.returnPressed.connect(self._on_login)
        self._login_form = QWidget()
        lf = QFormLayout(self._login_form)
        lf.setContentsMargins(0, 0, 0, 0)
        lf.addRow("Логін:", self._user)
        lf.addRow("Пароль:", self._password)
        note = QLabel("Пароль потрібен лише один раз: його обмінюють на ключ сесії й ніде не зберігають.")
        note.setWordWrap(True)
        note.setStyleSheet("color: palette(placeholder-text);")
        lf.addRow(note)
        self._error = QLabel()
        self._error.setWordWrap(True)
        self._error.setStyleSheet("color: #C62828;")
        self._error.hide()
        self._login_btn = QPushButton("Увійти")
        self._login_btn.clicked.connect(self._on_login)
        self._logout_btn = QPushButton("Вийти")
        self._logout_btn.clicked.connect(self._on_logout)
        buttons = QHBoxLayout()
        buttons.addWidget(self._state, 1)
        buttons.addWidget(self._login_btn)
        buttons.addWidget(self._logout_btn)
        al = QVBoxLayout(acc)
        al.addWidget(self._login_form)
        al.addWidget(self._error)
        al.addLayout(buttons)

        # --- Інше ---
        self._autostart = QComboBox()
        self._autostart.addItem("Не запускати автоматично", autostart.OFF)
        self._autostart.addItem("Під час входу в систему", autostart.LOGIN)
        self._autostart.addItem("Коли запускається Sidra", autostart.PLAYER)
        i = self._autostart.findData(settings.autostart)
        self._autostart.setCurrentIndex(max(i, 0))
        start_row = QFormLayout()
        start_row.addRow("Автозапуск (згорнуто в трей):", self._autostart)
        storage = QLabel(
            "Секрети зберігаються в системному сховищі паролів (KWallet / gnome-keyring)."
            if settings.secure_storage else
            "Системного сховища паролів немає — секрети у файлі, доступному лише вам."
        )
        storage.setWordWrap(True)
        storage.setStyleSheet("color: palette(placeholder-text);")

        box = QDialogButtonBox()
        box.addButton("Зберегти", QDialogButtonBox.AcceptRole)
        box.addButton("Скасувати", QDialogButtonBox.RejectRole)
        box.accepted.connect(self._on_save)
        box.rejected.connect(self.close)

        root = QVBoxLayout(self)
        root.addWidget(api)
        root.addWidget(acc)
        root.addLayout(start_row)
        root.addWidget(storage)
        root.addStretch(1)
        root.addWidget(box)
        self._refresh()

    def _refresh(self) -> None:
        logged_in = bool(self._session_key)
        self._state.setText(f"✓ Увійшли як {self._user_name}" if logged_in else "Вхід не виконано")
        self._state.setStyleSheet("color: #2E7D32;" if logged_in else "color: palette(placeholder-text);")
        self._login_form.setVisible(not logged_in)
        self._login_btn.setVisible(not logged_in)
        self._logout_btn.setVisible(logged_in)

    def _show_error(self, text: str | None) -> None:
        self._error.setText(text or "")
        self._error.setVisible(bool(text))

    def _on_login(self) -> None:
        api_key = self._api_key.text().strip()
        api_secret = self._api_secret.text().strip()
        user = self._user.text().strip()
        password = self._password.text()
        if not api_key or not api_secret:
            self._show_error("Спершу вкажіть API key і Shared secret.")
            return
        if not user or not password:
            self._show_error("Вкажіть логін і пароль last.fm.")
            return
        self._login_btn.setEnabled(False)
        self._show_error(None)
        client = LastFmClient(api_key, api_secret)
        self._worker.run(lambda: client.get_mobile_session(user, password), self._login_done)

    def _login_done(self, result, exc) -> None:
        self._login_btn.setEnabled(True)
        if exc is not None:
            if isinstance(exc, LastFmError) and exc.code == 4:
                msg = "Неправильний логін або пароль."
            elif isinstance(exc, LastFmError) and exc.code in (10, 26):
                msg = "last.fm не приймає цей API key. Перевірте API key і Shared secret."
            elif isinstance(exc, LastFmError) and exc.code == 13:
                msg = "Неправильний Shared secret."
            else:
                msg = f"Не вдалося увійти: {exc}"
            self._show_error(msg)
            self._refresh()
            return
        self._user_name, self._session_key = result
        self._password.clear()
        log.write(f"Вхід у last.fm як {self._user_name}")
        # Успішний вхід зберігаємо одразу — щоб не загубити сесію, якщо вікно закриють хрестиком.
        self._commit()
        self._refresh()

    def _on_logout(self) -> None:
        self._session_key = ""
        self._refresh()

    def _on_save(self) -> None:
        if self._commit():
            self.close()

    def _commit(self) -> bool:
        s = self._settings
        new_key = self._api_key.text().strip()
        # Сесія прив'язана до API key: якщо ключ змінили, стара сесія вже недійсна.
        if new_key != s.api_key and s.api_key and self._session_key == s.session_key:
            self._session_key = ""
        s.api_key = new_key
        s.api_secret = self._api_secret.text().strip()
        s.user_name = self._user_name if self._session_key else ""
        s.session_key = self._session_key
        s.autostart = self._autostart.currentData()
        try:
            s.save()
        except SecretStoreUnavailable:
            self._show_error("Не вдалося зберегти секрети: сховище паролів заблоковане або недоступне.")
            return False
        try:
            autostart.apply(s.autostart)
        except OSError as e:
            log.error("автозапуск", e)
        self.applied.emit()
        return True
