# Wiki Stack

Самостоятельно размещаемая командная wiki с AI-чатом и загрузкой документов.
Построена на [OtterWiki](https://otterwiki.com) и OpenAI.

## Что включено

- **OtterWiki** — чистая wiki на основе git с настраиваемым интерфейсом
- **wiki-api** — лёгкий FastAPI-сервис:
  - `/chat` — AI-ответы через SSE на основе локального поиска по markdown-слоям LLM-Wiki (`wiki-data/repository` + опционально `wiki-data/llm-wiki`) + GPT
  - `/ingest` — загрузка PDF/DOCX/Markdown → LLM структурирует → страницы записываются в git
- **AI Chat Widget** — плавающая кнопка чата на каждой странице wiki
- **OpenWebUI** — веб-интерфейс для AI-ассистента и текстовых запросов
- **OpenWebUI Pipe** — готовый pipe для интеграции с OpenWebUI

## Архитектура

```
┌─────────────────────────────────────────────┐
│                  Браузер                     │
│  OtterWiki UI  +  AI Chat Widget (custom.js) │
└──────────────────┬──────────────────────────┘
                   │ SSE  /chat
┌──────────────────▼──────────────────────────┐
│               wiki-api (FastAPI)             │
│   GET  /chat    →  локальный поиск по markdown + GPT │
│   POST /ingest  →  извлечение + LLM + git            │
└──────┬──────────────────────┬─────────────────────────┘
  │                      │
┌──────▼──────────────┐  ┌────▼───────────────────┐
│ wiki-data/repository│  │ wiki-data/llm-wiki    │
│ страницы для людей  │  │ метаданные для AI      │
└─────────────────────┘  └────────────────────────┘
```

## Требования

- Docker и Docker Compose
- API-ключ OpenAI (для AI-чата и загрузки документов)
- Docker Desktop (или Docker Engine) должен быть запущен до `docker compose up`

## Быстрый старт

```bash
# 1. Клонируйте репозиторий
git clone <repo-url> wiki-stack
cd wiki-stack

# 2. Скопируйте файл окружения и заполните значения
cp .env.example .env
# Отредактируйте .env: установите OTTERWIKI_SECRET_KEY, OTTERWIKI_ADMIN_*, OPENAI_API_KEY

# 3. Запустите все сервисы
docker compose up -d --build

# 4. Откройте wiki
http://localhost:8080

# 5. Откройте OpenWebUI
http://localhost:3000

# 6. Войдите в wiki с учётными данными из .env
```

Для Windows PowerShell (шаг 2):

```powershell
Copy-Item .env.example .env
```

Готово. AI-виджет чата появится в правом нижнем углу каждой страницы wiki.

## Настройка

| Переменная | Описание | По умолчанию |
|------------|----------|--------------|
| `OTTERWIKI_SECRET_KEY` | Секретный ключ Flask — укажите случайное значение | `change-me-to-random-secret` |
| `OTTERWIKI_SITE_NAME` | Название wiki в навигации | `My Wiki` |
| `OTTERWIKI_ADMIN_EMAIL` | Email администратора | `admin@example.com` |
| `OTTERWIKI_ADMIN_NAME` | Отображаемое имя администратора | `Admin` |
| `OTTERWIKI_ADMIN_PASSWORD` | Пароль администратора | `change-me` |
| `OTTERWIKI_PORT` | Порт OtterWiki на хосте | `8080` |
| `OPENAI_API_KEY` | API-ключ OpenAI — необходим для AI-функций | — |
| `WIKI_API_PORT` | Порт wiki-api на хосте | `8000` |
| `OPENWEBUI_PORT` | Порт OpenWebUI на хосте | `3000` |
| `WIKI_AUTHOR_NAME` | Имя автора git-коммитов при загрузке | `Wiki Bot` |
| `WIKI_AUTHOR_EMAIL` | Email автора git-коммитов при загрузке | `wiki@example.com` |
| `WIKI_CHAT_API_URL` | Публичный URL wiki-api для браузера (например, `http://localhost:8000`) | — |

## AI-функции

### Виджет чата

На каждой странице wiki есть плавающая кнопка **💬** в правом нижнем углу.

При нажатии открывается панель чата. Пользователь задаёт вопрос; wiki-api ищет релевантный
контекст в `wiki-data/repository/` и `wiki-data/llm-wiki/`, затем через SSE передаёт ответ,
сгенерированный GPT.
Ссылки на источники отображаются над ответом.

Виджет берёт URL API из `window.WIKI_CONFIG.chatApiUrl`, который генерируется
`entrypoint.sh` из переменной окружения `WIKI_CHAT_API_URL`.

### Загрузка документов

Загрузите PDF, DOCX или Markdown-файл в endpoint `/ingest`:

```bash
curl -X POST http://localhost:8000/ingest \
  -F "file=@policy.pdf" \
  -F "source_name=Политика отпусков"
```

**Что происходит:**
1. Из файла извлекается текст
2. GPT структурирует его в slug / title / tags / summary_md / подстраницы-сущности
3. Markdown-файлы записываются в `wiki-data/repository/` и коммитятся в git
4. Страницы сразу появляются в OtterWiki
5. Новые страницы сразу становятся доступны для поиска в чате

## Интеграция с OpenWebUI

Импортируйте `openwebui/pipe_wiki.py` как pipe в вашем экземпляре OpenWebUI.

Pipe намеренно упрощён: он отправляет только текст вопроса пользователя в `/chat`
и возвращает поток текстовых токенов ответа. Анализ URL и обработка внешних ссылок не используются.

OpenWebUI поднимается этим `docker compose` и по умолчанию доступен на
`http://localhost:3000`.

Где прописывается адрес:
1. Откройте OpenWebUI: `http://localhost:3000`
2. Перейдите в Pipelines / Functions и импортируйте `openwebui/pipe_wiki.py`
3. В настройках valve задайте `wiki_api_url`:
  - `http://wiki-api:8000/chat`, если OpenWebUI в этом compose-стеке (по умолчанию)
  - `http://localhost:8000/chat`, если OpenWebUI запущен вне Docker

## Кастомизация

### Брендинг

Отредактируйте `otterwiki/custom/custom.css` и измените CSS-переменные в `:root`:

```css
:root {
    --wiki-primary: #4A90D9;       /* основной цвет */
    --wiki-primary-light: #A8D1F0; /* светлый акцент */
    --wiki-primary-pale: #F0F7FF;  /* фоновый оттенок */
    --wiki-primary-dark: #2E6DAD;  /* тёмный акцент для hover */
}
```

### Логотип

Разместите изображение в `otterwiki/custom/` и настройте параметр `SITE_LOGO` в OtterWiki
(см. документацию OtterWiki).

### Текст виджета чата

Отредактируйте `otterwiki/custom/customBody.html` для изменения заголовка панели и placeholder.

## Данные и персистентность

Страницы wiki хранятся в `wiki-data/repository/` как обычные Markdown-файлы под git.
Опциональный слой метаданных для AI хранится в `wiki-data/llm-wiki/`.

Оба варианта сохраняются между перезапусками. Для резервного копирования достаточно
скопировать каталог `wiki-data/`.

## Двухслойная архитектура

Этот проект реализует концепт **LLM-Wiki** (см. [wiki-data/README.md](wiki-data/README.md)):

- **Слой 1 (UX)** — `wiki-data/repository/`: читаемые страницы в OtterWiki
- **Слой 2 (LLM)** — `wiki-data/llm-wiki/` (опционально): структурированные метаданные для AI-агентов

Подробнее — в [gist Андрея Карпати о LLM-Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f).

## Участие в разработке

См. [CONTRIBUTING.md](CONTRIBUTING.md).

## Лицензия

MIT — см. [LICENSE](LICENSE).
