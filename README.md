# Kvadropaseka Content Engine

Минимальный Python-каркас для подготовки контента «Квадропасеки»: пакеты контента, черновики, история версий текста и согласование статусов. Сейчас это локальный безопасный фундамент — генерация через API и публикация в Telegram не реализованы.

## Возможности

- Конфигурация через `.env` на базе `python-dotenv`.
- SQLite-таблицы: `content_packages`, `drafts`, `text_versions`, `approvals`.
- История версий текста и журнал переходов согласования.
- Проверяемые переходы статусов: `draft`, `in_review`, `changes_requested`, `approved`, `rejected`, `published`.
- Тесты для статусов и базы данных.
- Публикация выключена по умолчанию; секреты не хранятся в репозитории.

## Запуск в Windows PowerShell

Установи Python 3.11+ (подойдёт и более новая версия), скачай репозиторий и открой PowerShell в папке проекта.

```powershell
py --version
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
```

Если PowerShell блокирует активацию окружения, выполни в этом окне:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\\.venv\\Scripts\\Activate.ps1
```

Установи зависимости и создай локальный файл настроек:

```powershell
pip install -r requirements.txt
Copy-Item .env.example .env
```

Запусти тесты:

```powershell
python -m pytest -v
```

Создай базу данных:

```powershell
python -c "from app.config import get_settings; from app.database import Database; s=get_settings(); Database(s.database_path).initialize(); print('База создана:', s.database_path)"
```

## Структура

```text
app/
  config.py
  database.py
  statuses.py
  publishers/       # заглушка, ничего не отправляет
prompts/            # место для шаблонов промптов
tests/
.env.example
.gitignore
requirements.txt
```

## Важные ограничения

- Система не отправляет сообщения, не публикует посты и не вызывает внешние API.
- Не добавляй токены, пароли и реальные ключи в GitHub. Храни их только локально в `.env` (который исключён из Git).
- `published` — предусмотренный статус будущего процесса, а не подтверждение реальной публикации.
