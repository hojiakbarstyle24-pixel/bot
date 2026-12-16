# Salomnyeong Telegram bot

TOPIK testlari, podkastlar, materiallar va koreyscha so‘z kartochkalari uchun Telegram bot.

## Ishga tushirish

1. Python 3.10+ o‘rnating va bog‘liqliklarni yuklang:

   ```sh
   python -m pip install -r requirements.txt
   ```

2. BotFather’dan bot tokenini oling va environment variable’larni sozlang:

   ```sh
   export BOT_TOKEN="your-telegram-bot-token"
   export ADMIN_ID="your-telegram-user-id"
   ```

   `ADMIN_ID` berilmasa, admin buyruqlari hech bir foydalanuvchiga berilmaydi. Ma’lumotlar bazasi sukut bo‘yicha `bot.db` faylida saqlanadi; kerak bo‘lsa `DB_PATH` bilan boshqa yo‘l ko‘rsating.

3. Botni ishga tushiring:

   ```sh
   python bot.py
   ```

Admin sifatida `/admin` buyrug‘i orqali testlar, podkastlar va materiallar qo‘shing.
