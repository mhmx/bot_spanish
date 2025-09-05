import random
import telebot
from telebot import types
from config import TOKEN, DB_CONFIG
from PIL import Image, ImageDraw, ImageFont
import os
import csv
import mysql.connector
from mysql.connector import Error

bot = telebot.TeleBot(TOKEN, parse_mode='MarkdownV2')

FONT_PATH = 'gothamrnd_book.otf'
CSV_FILE_PATH = 'dictionary_es.csv'
MAX_ANSWERS = 3
IMAGE_DIMENSIONS = (800, 320)
INITIAL_FONT_SIZE = 130
MIN_FONT_SIZE = 20
TEMP_IMAGE_NAME = 'generated_image.png'

# Глобальные переменные для работы с базой данных
db_connection = None
db_cursor = None


def escape_markdown(text):
    """Экранирует специальные символы для MarkdownV2"""
    special_chars = ['_', '*', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
    for char in special_chars:
        text = text.replace(char, f'\\{char}')
    return text


def connect_to_database():
    """Устанавливает соединение с базой данных MySQL"""
    global db_connection, db_cursor
    try:
        db_connection = mysql.connector.connect(**DB_CONFIG)
        db_cursor = db_connection.cursor(dictionary=True)
        print('Соединение с БД установлено')
        return True
    except Error as e:
        print(f"Ошибка подключения к базе данных: {e}")
        return False


def create_tables():
    """Создает необходимые таблицы в базе данных"""
    try:
        create_table_query = """
        CREATE TABLE IF NOT EXISTS dictionary (
            id INT AUTO_INCREMENT PRIMARY KEY,
            theme VARCHAR(100) NOT NULL,
            word VARCHAR(200) NOT NULL,
            translation VARCHAR(200) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE KEY unique_word_theme (word, theme)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
        
        db_cursor.execute(create_table_query)
        db_connection.commit()
        return True
        
    except Error as e:
        print(f"Ошибка создания таблиц: {e}")
        return False


def load_dictionary():
    """Загружает словарь из базы данных и возвращает структуру {тема: {слово: перевод}}"""
    themes_dict = {}
    
    try:
        query = "SELECT theme, word, translation FROM dictionary ORDER BY theme, word"
        db_cursor.execute(query)
        results = db_cursor.fetchall()
        
        for row in results:
            theme = row['theme'].strip()
            word = row['word'].strip()
            translation = row['translation'].strip()
            
            if theme not in themes_dict:
                themes_dict[theme] = {}
            themes_dict[theme][word] = translation
        print('Словарь загружен, приятной игры')
            
    except Error as e:
        print(f"Ошибка загрузки словаря: {e}")
        
    return themes_dict


# Подключаемся к базе данных и загружаем словарь
if connect_to_database():
    create_tables()
    themes = load_dictionary()
else:
    print("Не удалось подключиться к базе данных. Завершение работы.")
    exit(1)


def generate_image(text):
    """Генерирует изображение с текстом, автоматически подбирая размер шрифта"""
    image_width, image_height = IMAGE_DIMENSIONS
    font_size = INITIAL_FONT_SIZE
    
    # Создаем изображение
    image = Image.new('RGB', (image_width, image_height), 'white')
    draw = ImageDraw.Draw(image)
    
    # Подбираем размер шрифта
    while font_size > MIN_FONT_SIZE:
        font = ImageFont.truetype(FONT_PATH, font_size)
        text_bbox = draw.textbbox((0, 0), text, font=font)
        text_width = text_bbox[2] - text_bbox[0]
        
        if text_width <= image_width - 40:  # Увеличиваем отступы
            break
        font_size -= 5  # Уменьшаем размер быстрее
    
    # Центрируем текст
    x_position = (image_width - text_width) // 2
    y_position = (image_height - font_size) // 2 - 20
    
    draw.text((x_position, y_position), text, fill="black", font=font)
    
    # Сохраняем изображение
    image.save(TEMP_IMAGE_NAME)
    return TEMP_IMAGE_NAME


@bot.message_handler(commands=['start'])
def start(message):
    show_main_menu(message.chat.id)


@bot.message_handler(commands=['hello'])
def hello(message):
    first_name = message.from_user.first_name or "друг"
    greeting_text = f"Привет, {escape_markdown(first_name)}\\!"
    bot.send_message(message.chat.id, greeting_text, parse_mode='MarkdownV2')


def show_main_menu(chat_id, message_id=None):
    """Показывает главное меню бота"""
    keyboard = types.InlineKeyboardMarkup()
    
    # Все кнопки в одну колонку
    keyboard.add(types.InlineKeyboardButton(text="🎯 Квиз", callback_data="quiz"))
    keyboard.add(types.InlineKeyboardButton(text="📚 Карточки", callback_data="flashcards"))
    keyboard.add(types.InlineKeyboardButton(text="➕ Добавить слово", callback_data="add_word"))
    
    caption = (
        "Выберите тип игры или действие:"
    )
    
    with open('main_menu.png', 'rb') as img:
        if message_id:
            bot.edit_message_media(
                media=types.InputMediaPhoto(img, caption=caption),
                chat_id=chat_id,
                message_id=message_id,
                reply_markup=keyboard
            )
        else:
            bot.send_photo(
                chat_id,
                img,
                caption=caption,
                reply_markup=keyboard,
                parse_mode='MarkdownV2'
            )


@bot.callback_query_handler(func=lambda call: call.data in ["quiz", "flashcards", "add_word"])
def choose_game_type(call):
    game_type = call.data

    if game_type == "add_word":
        # Показываем форму добавления слова
        available_themes = "\n".join([f"✅ {escape_markdown(theme)}" for theme in themes.keys()])
        message_text = (
            "Введите строку следующего типа\\:\n\n    `Тема,Слово,Перевод`\n\n"
            "*Текущие темы:*\n\n"
            f"{available_themes}"
        )
        
        keyboard = types.InlineKeyboardMarkup()
        keyboard.add(types.InlineKeyboardButton(text="❌ Отменить ввод", callback_data="exit"))
        
        bot.edit_message_caption(
            caption=message_text,
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=keyboard,
            parse_mode='MarkdownV2'
        )
        
        # Регистрируем обработчик для следующего сообщения
        bot.register_next_step_handler(call.message, process_add_word_input)
        return

    # Для quiz и flashcards показываем выбор темы
    keyboard = types.InlineKeyboardMarkup()
    
    for theme_name in themes.keys():
        keyboard.add(types.InlineKeyboardButton(text=theme_name, callback_data=f"{game_type}_{theme_name}"))

    # Обновляем сообщение, предлагая выбрать тему
    bot.edit_message_caption(
        caption="Теперь выберите тему:",
        chat_id=call.message.chat.id,
        message_id=call.message.message_id,
        reply_markup=keyboard,
        parse_mode='MarkdownV2'
    )


@bot.callback_query_handler(func=lambda call: call.data.startswith("quiz_") or call.data.startswith("flashcards_"))
def handle_theme_selection(call):
    # Исправлено извлечение данных
    game_type, theme_name = call.data.split("_", 1)  # Разделяем данные по символу "_"

    if game_type == "quiz":
        choose_word(call, theme_name)  # Запуск игры "Квиз" с выбранной темой
    elif game_type == "flashcards":
        send_flashcard(call, theme_name)  # Запуск игры "Карточки" с выбранной темой


# Квиз: выбор слова и создание вариантов ответов
def choose_word(call, theme_name, caption=''):
    """Создает квиз с выбором правильного перевода"""
    theme = themes[theme_name]
    
    # Выбираем случайное слово
    word, correct_translate = random.choice(list(theme.items()))
    
    # Создаем варианты ответов
    answers = [correct_translate]
    
    # Добавляем неправильные варианты
    all_translations = list(theme.values())
    wrong_answers = [t for t in all_translations if t != correct_translate]
    
    # Выбираем случайные неправильные ответы
    if len(wrong_answers) >= MAX_ANSWERS - 1:
        answers.extend(random.sample(wrong_answers, MAX_ANSWERS - 1))
    else:
        answers.extend(wrong_answers)
    
    # Перемешиваем ответы
    random.shuffle(answers)
    correct_index = answers.index(correct_translate)
    
    # Создаем клавиатуру
    keyboard = types.InlineKeyboardMarkup()
    for i, answer in enumerate(answers):
        letter = chr(97 + i)  # a, b, c
        button_text = f"{letter}) {answer}"
        callback_data = f"answer_{theme_name}_{word}_{letter}_{chr(97 + correct_index)}"
        keyboard.add(types.InlineKeyboardButton(text=button_text, callback_data=callback_data))
    
    keyboard.add(types.InlineKeyboardButton(text='⏪ Выход', callback_data="exit"))
    
    # Отправляем изображение
    image_path = generate_image(word)
    try:
        with open(image_path, 'rb') as img:
            bot.edit_message_media(
                media=types.InputMediaPhoto(img, caption=f"{caption}Выберите перевод:", parse_mode='MarkdownV2'),
                chat_id=call.message.chat.id,
                message_id=call.message.message_id,
                reply_markup=keyboard
            )
    finally:
        # Всегда удаляем временный файл
        if os.path.exists(image_path):
            os.remove(image_path)


@bot.callback_query_handler(func=lambda call: call.data.startswith("answer_"))
def check_answer(call):
    _, theme_name, word, selected_letter, correct_letter = call.data.split("_")

    if selected_letter == correct_letter:
        caption = f'✅ Правильно\\!\n*{escape_markdown(word)}* — это *"{escape_markdown(themes[theme_name][word])}"*\n\n'
    else:
        caption = f'❌ Неправильно\\!\n*{escape_markdown(word)}* — это *"{escape_markdown(themes[theme_name][word])}"*\n\n'

    choose_word(call, theme_name, caption)


def send_flashcard(call, theme_name, show_translation=False, word=None, translation=None):
    """Показывает карточку со словом"""
    if word is None or translation is None:
        theme = themes[theme_name]
        word, translation = random.choice(list(theme.items()))

    if not show_translation:
        image_path = generate_image(word)
    else:
        image_path = None

    keyboard = types.InlineKeyboardMarkup()
    if not show_translation:
        keyboard.add(types.InlineKeyboardButton(text="❔ Показать перевод", callback_data=f"reveal_{theme_name}_{word}"))
    else:
        keyboard.add(types.InlineKeyboardButton(text=f"✅ {translation}", callback_data="noop"))

    keyboard.add(types.InlineKeyboardButton(text="⏩ Следующее слово", callback_data=f"flashcard_{theme_name}"))
    keyboard.add(types.InlineKeyboardButton(text="⏪ Выход", callback_data="exit"))

    if image_path:
        try:
            with open(image_path, 'rb') as img:
                bot.edit_message_media(
                    media=types.InputMediaPhoto(img),
                    chat_id=call.message.chat.id,
                    message_id=call.message.message_id,
                    reply_markup=keyboard
                )
        finally:
            # Всегда удаляем временный файл
            if os.path.exists(image_path):
                os.remove(image_path)
    else:
        bot.edit_message_reply_markup(
            chat_id=call.message.chat.id,
            message_id=call.message.message_id,
            reply_markup=keyboard
        )


@bot.callback_query_handler(func=lambda call: call.data.startswith("reveal_"))
def reveal_translation(call):
    _, theme_name, word = call.data.split("_")
    translation = themes[theme_name][word]
    send_flashcard(call, theme_name, show_translation=True, word=word, translation=translation)


@bot.callback_query_handler(func=lambda call: call.data == "noop")
def noop_callback(call):
    bot.answer_callback_query(call.id, text="Перевод уже показан")


@bot.callback_query_handler(func=lambda call: call.data.startswith("flashcard_"))
def show_next_flashcard(call):
    _, theme_name = call.data.split("_")
    send_flashcard(call, theme_name)


@bot.callback_query_handler(func=lambda call: call.data == "exit")
def exit_to_main_menu(call):
    show_main_menu(call.message.chat.id, call.message.message_id)


def add_word_to_database(theme, word, translation):
    """Добавляет слово в базу данных с проверкой корректности данных"""
    try:
        # Проверяем, что данные не содержат запятые
        if ',' in theme or ',' in word or ',' in translation:
            raise ValueError("Данные не должны содержать запятые")
        
        # Проверяем, что поля не пустые
        if not theme.strip() or not word.strip() or not translation.strip():
            raise ValueError("Все поля должны быть заполнены")
        
        # Нормализуем данные
        theme = theme.strip().capitalize()
        word = word.strip().lower()
        translation = translation.strip().lower()
        
        # Проверяем, не существует ли уже такое слово в теме
        check_query = "SELECT id FROM dictionary WHERE theme = %s AND word = %s"
        db_cursor.execute(check_query, (theme, word))
        
        if db_cursor.fetchone():
            raise ValueError(f"Слово '{word}' уже существует в теме '{theme}'")
        
        # Добавляем слово
        insert_query = "INSERT INTO dictionary (theme, word, translation) VALUES (%s, %s, %s)"
        db_cursor.execute(insert_query, (theme, word, translation))
        db_connection.commit()
        
        return True
        
    except Error as e:
        print(f"Ошибка добавления слова: {e}")
        raise
    except ValueError as e:
        raise


# Функция обработки ввода пользователя
def process_add_word_input(message):
    """Обрабатывает ввод нового слова от пользователя"""
    user_input = message.text.strip()
    
    # Проверяем формат
    parts = user_input.split(',')
    
    if len(parts) != 3:
        error_msg = (
            "❌ *Ошибка формата\\!*\n\n"
            "Введите строку в формате:\n"
            "`Тема,Слово,Перевод`\n\n"
            "Например:\n"
            "`Еда,hola,привет`"
        )
        bot.send_message(message.chat.id, error_msg, parse_mode='MarkdownV2')
        bot.register_next_step_handler(message, process_add_word_input)
        return
    
    # Обрабатываем данные
    theme, word, translation = [part.strip() for part in parts]
    
    # Валидация
    if not all([theme, word, translation]):
        bot.send_message(message.chat.id, "❌ Все поля должны быть заполнены!")
        bot.register_next_step_handler(message, process_add_word_input)
        return
    
    # Нормализуем данные
    theme = theme.capitalize()
    word = word.lower()
    translation = translation.lower()
    
    try:
        # Добавляем в базу данных
        add_word_to_database(theme, word, translation)
        
        # Обновляем словарь в памяти
        global themes
        themes = load_dictionary()
        
        # Сообщаем об успешном добавлении
        success_msg = (
            f"✅ *Слово успешно добавлено в тему \"{escape_markdown(theme)}\"*\n\n"
            f"  `{escape_markdown(word)} ({escape_markdown(translation)})`"
        )
        bot.send_message(message.chat.id, success_msg, parse_mode='MarkdownV2')
        
        # Возвращаемся в главное меню
        show_main_menu(message.chat.id)
        
    except Exception as e:
        error_msg = f"❌ Ошибка при сохранении: {str(e)}"
        bot.send_message(message.chat.id, error_msg)
        # Регистрируем новый обработчик для следующего ввода
        bot.register_next_step_handler(message, process_add_word_input)


bot.infinity_polling()