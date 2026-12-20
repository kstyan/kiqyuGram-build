# kiqyuGram · AyuGram для iOS 13.5

Открытые изменения для неофициального клиента Telegram на iOS. Скрипт загружает закреплённую версию исходников, применяет патчи AyuGram, сверяет дерево Git и собирает приложение для iPhone на Mac с Apple Silicon.

Снег в чате рисуется на всей площади обоев за историей сообщений. При переходе в фон анимация сохраняет положение снежинок. В настройках также есть выбор иконки, метки удалённых сообщений и насыщенности персональных цветов.

## Локальная сборка

На Mac с Apple Silicon выберите Xcode 27.1 и установите Metal Toolchain. Получите [собственную пару Telegram API](https://core.telegram.org/api/obtaining_api_id). Никогда не добавляйте её в Git.

```sh
python3 build.py --sources
python3 build.py --number 24
```

Первая команда проверяет исходники и работает также на Linux. Вторая запросит API ID и API hash в терминале и соберёт неподписанный файл в каталоге `output`. Для установки обычным способом подпишите приложение и расширения. Сборка содержит параметры вашего API. Не публикуйте IPA, конфигурацию или рабочий каталог Telegram-iOS.

## GitHub Actions

В своём репозитории задайте четыре секрета Actions. Используйте отдельный случайный пароль для архива.

| Секрет | Значение |
| --- | --- |
| `TELEGRAM_API_ID` | ID приложения из my.telegram.org |
| `TELEGRAM_API_HASH` | API hash приложения |
| `TELEGRAM_PAIR_SHA256` | SHA-256 строки `ID:hash` без перевода строки, hash в нижнем регистре |
| `IPA_PASSWORD` | 24–100 случайных символов из букв латиницы, цифр, дефиса и подчёркивания |

Для получения контрольной суммы локально выполните команду в терминале. Ввод параметров скрыт.

```sh
python3 -c 'import getpass,hashlib; i=getpass.getpass("API ID ").strip(); h=getpass.getpass("API hash ").strip().lower(); print(hashlib.sha256((i+":"+h).encode()).hexdigest())'
```

В Actions выберите **AyuGram iOS 13.5 → Run workflow → main**. Сборка запускается вручную. Перед запуском проверяйте код и права доступа к репозиторию. В открытом проекте логи и артефакты видны другим пользователям. В артефакты загружается только проверенный архив 7z с паролем. Для извлечения IPA используйте 7-Zip.

## Исходные проекты

- [Telegram iOS 13.5](https://github.com/TelegramMessenger/Telegram-iOS/tree/4334a025cfdfcbf10ed5d98d5f07914797e7c19f) · `4334a025cfdfcbf10ed5d98d5f07914797e7c19f`
- [AyuGram iOS 13.0](https://github.com/ichmagmaus111/ayugram-ios/tree/b2dfec76ec9d1480c0ce23cfc979bd2b147cbd7e) · `b2dfec76ec9d1480c0ce23cfc979bd2b147cbd7e`
- [Значки AyuGram Desktop](https://github.com/AyuGram/AyuGramDesktop/tree/b4ae06c3e4b9831027c863e5dbb0a70fe8b66404/Telegram/Resources/art/ayu) · `b4ae06c3e4b9831027c863e5dbb0a70fe8b66404`
