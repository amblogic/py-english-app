"""
EnglishCard - Приложение для изучения английского языка
"""

from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
import streamlit as st
from PIL import Image
import pandas as pd
import random

# импортируй свои модели
from orm import User, UserWord, CommonWord, LearningStat, create_tables, get_engine

engine = get_engine()
# ============================================================
# НАСТРОЙКА СТРАНИЦЫ
# ============================================================
st.set_page_config(
    page_title="EnglishCard - Изучение английского", page_icon="📚", layout="wide"
)

# Инициализация состояния сессии
if "authenticated" not in st.session_state:
    st.session_state["authenticated"] = False

if "answer" not in st.session_state:
    st.session_state.answer = None
if "word" not in st.session_state:
    st.session_state.word = None

if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "username" not in st.session_state:
    st.session_state.username = None

# ============================================================
# РАБОТА С БАЗОЙ ДАННЫХ (НЕОБХОДИМО РЕАЛИЗОВАТЬ)
# ============================================================


def init_database():
    """
    Создает необходимые таблицы в том случае если они не существуют.
    Таблица common_words заполняется несколькими начальными словами
    """
    create_tables()
    pass


def login_user(username):
    """
    Проверяет существует ли пользователь в БД, если не существует - создает
    Аутентифицирует пользователя

    """

    st.session_state["authenticated"] = True
    with Session(engine) as session:
        # проверка на существование пользователя в БД
        user = get_or_create_user(session, username)
        st.session_state["user_id"] = user.id
        st.session_state["username"] = user.username
    pass


def get_or_create_user(session: Session, username: str) -> User:
    """
    Получение пользователя или создает нового
    """
    user = get_user_by_username(session, username)

    if user:
        return user

    user = User(username=username)
    session.add(user)

    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        # если другой поток создал — просто достаём
        user = get_user_by_username(session, username)

    return user


# ----------------------
# Функции для выборки слов из БД
# ----------------------
def get_user_by_username(session: Session, username: str) -> User | None:
    return session.query(User).filter(User.username == username).first()


def get_user_word_by_name(session: Session, name: str) -> UserWord | None:
    return session.query(UserWord).filter(UserWord.russian_word == name).first()


def get_user_words_count():
    with Session(engine) as session:
        return (
            session.query(func.count())
            .select_from(UserWord)
            .filter(UserWord.user_id == st.session_state.user_id)
            .scalar()
        )


def get_common_words_count():
    with Session(engine) as session:
        return session.query(func.count()).select_from(CommonWord).scalar()


def get_all_words():
    """
    Возвращает список словарей: [{'id': 1, 'russian_word': 'красный', 'english_word': 'red'}, ...]
    список перемешивается каждый раз при вызове.
    Из списка удаляется слово, которое сейчас тестируется.
    """
    all_words = []
    # получение всех объектов
    with Session(engine) as session:
        CommonWords = session.query(CommonWord).all()
        for word in CommonWords:
            all_words.append(word)
        if st.session_state.user_id > 0:
            UserWords = session.query(UserWord).all()
            for word in UserWords:
                all_words.append(word)
    # уберем слово из списка, чтобы оно не вывелосьт повторно
    if st.session_state.word:
        all_words[:] = [item for item in all_words if item != st.session_state.word]

    random.shuffle(all_words)

    return all_words


def add_personal_word(user_id, russian_word, english_word):
    """
    Добавляет персональное слово для пользователя
    Проверяет, нет ли уже такого слова
    Возвращает True/False
    """
    with Session(engine) as session:
        word = get_user_word_by_name(session, russian_word)

        if word:
            return False

        word = UserWord(
            russian_word=russian_word, english_word=english_word, user_id=user_id
        )
        session.add(word)

        try:
            session.commit()
            return True
        except IntegrityError:
            session.rollback()
            # если другой поток создал — просто достаём
            word = get_user_by_username(session, russian_word)

    return False


def get_statistics(user_id):
    """
    TODO: Получить статистику пользователя
    Возвращает словарь со статистикой
    """
    with Session(engine) as session:
        stats = (
            session.query(LearningStat)
            .options(
                joinedload(LearningStat.common_word),
                joinedload(LearningStat.user_word),
                joinedload(LearningStat.user),
            )
            .filter(LearningStat.user_id == user_id)
            .all()
        )

    data = []

    for s in stats:
        if s.common_word:
            word_ru = s.common_word.russian_word
            word_en = s.common_word.english_word
            source = "Общий"
        elif s.user_word:
            word_ru = s.user_word.russian_word
            word_en = s.user_word.english_word
            source = "Пользовательский"
        else:
            word_ru = "—"
            word_en = "—"
            source = "unknown"

        accuracy = (
            (s.correct_answers / s.total_attempts) * 100 if s.total_attempts else 0
        )

        data.append(
            {
                "Слово": word_ru,
                "Словарь": source,
                "Правильных ответов": s.correct_answers,
                "Всего попыток": s.total_attempts,
                "Точность %": round(accuracy, 2),
                "Последняя попытка": s.last_reviewed,
            }
        )

    return pd.DataFrame(data)

    pass


# ============================================================
# ИНТЕРФЕЙС ПРИЛОЖЕНИЯ (НЕОБХОДИМО ДОРАБОТАТЬ)
# ============================================================


# Функция для выхода
def logout():
    st.session_state["authenticated"] = False
    del st.session_state["user_id"]
    del st.session_state["username"]


def render_sidebar():
    """
    Рендеринг боковой панели с полем для ввода имени пользователя
    - выводит кол-во слов в словарях
    """
    with st.sidebar:
        st.title("Авторизация")

        if not st.session_state["authenticated"]:
            # Ввод имени, если пользователь не вошел
            username = st.text_input("Логин")

            if st.button("Войти") or username:
                if username:
                    login_user(username)
                    st.rerun()  # Перезапуск для обновления интерфейса
            st.warning("Авторизуйтесь для более полного функционала")
        else:
            # Элементы управления, если пользователь уже вошел
            st.write(f"Вы: {st.session_state.username}")
            if st.button("Выйти"):
                logout()
                st.rerun()
            count = get_user_words_count()
            count_common = get_common_words_count()
            st.write(
                f"Всего слов в изучении: {get_common_words_count()+get_user_words_count()}"
            )
            st.write(f"Из них пользовательских: {get_user_words_count()}")


def render_study_tab():
    """
    Рендеринг вкладки изучения слов
    - Отображение текущего слова на русском
    - 4 кнопки с вариантами перевода
    - Кнопка следующего слова
    """
    # если прошлый ответ был верным выбираем произвольные 4 слова
    if not st.session_state.word:
        words = get_all_words()[:4]
        st.session_state.word = random.choice(words)
    # если прошлый ответ был некорректным меняем 3 слова
    else:
        words = get_all_words()[:3]
        words.append(st.session_state.word)
    random.shuffle(words)
    st.header("📖 Изучаем слова")
    st.subheader(f"Слово: {st.session_state.word.russian_word}")
    st.subheader("Выбери верный английский перевод: ")
    st.divider()

    # Создаем 4 колонки одинаковой ширины
    cols = st.columns(4)
    # Размещаем кнопки внутри колонок
    for i, word in enumerate(words):
        # Размещаем кнопку в соответствующей колонке
        with cols[i]:
            st.button(
                word.english_word,
                width="stretch",
                on_click=handle_answer,
                args=(
                    st.session_state.word,
                    "good" if word == st.session_state.word else "bad",
                ),
                key=f"btn_{i}",
            )
    if st.button(
        "Следующее слово",
        width="stretch",
        key="btn_next",
    ):
        st.session_state.word = None
        st.session_state.answer = None
        st.rerun()

    if st.session_state.answer and st.session_state.answer != "good":
        st.warning(f"Неверный ответ. Попробуйте еще раз")
    pass


def handle_answer(word, answer):
    st.session_state.answer = answer
    if answer == "good":
        st.session_state.word = None
    if st.session_state.user_id:
        word.update_stats(st.session_state.user_id, True if answer == "good" else False)


def render_add_word_tab():
    """
    Рендеринг вкладки добавления слова
    - Поле для ввода слова на русском
    - Поле для ввода перевода
    - Кнопка добавления
    - Уведомление об успешном добавлении
    """
    if st.session_state.user_id:
        with st.form(key="add_form", clear_on_submit=True):
            st.write("Добавьте слово в словарь")
            # Создаем 4 колонки одинаковой ширины
            cols = st.columns(4)
            with cols[0]:
                ru_word = st.text_input("Русское слово", key="ru_word_input")
            with cols[1]:
                en_word = st.text_input("Английское слово", key="en_word_input")

            if st.form_submit_button(label="Добавить"):
                if ru_word and en_word:
                    if add_personal_word(st.session_state.user_id, ru_word, en_word):
                        st.success(f"Слово добавлено")
                        st.rerun()
                    else:
                        st.warning(f"Слово уже существует в словаре")
                else:
                    st.warning(f"Заполните оба поля")

    pass


def render_delete_word_tab():
    """
    Рендеринг вкладки удаления слова
    - Выпадающий список с персональными словами пользователя
    - Кнопка удаления
    - Подтверждение удаления
    """
    UserWords = []
    if st.session_state.user_id > 0:
        # получение всех объектов
        with Session(engine) as session:
            UserWords = (
                session.query(UserWord)
                .filter(UserWord.user_id == st.session_state.user_id)
                .all()
            )

        with st.form(key="delete_form", clear_on_submit=True):
            # выпадающий список
            selected_word = st.selectbox(
                "Выберите слово",
                UserWords,
                format_func=lambda word: word.russian_word,  # Отображаем только русское значение
            )
            if st.form_submit_button(label="Удалить"):
                selected_word.delete()
                st.rerun()
    pass


def render_statistics_tab(user_id):
    """
    Рендеринг Вкладки статистики
    - Список изученных слов
    - Количество попыток
    - Процент правильных ответов
    - История последних попыток
    """
    df = get_statistics(user_id)

    st.dataframe(df, width="stretch", hide_index=True, height="content")
    pass


def render_schema():
    """
    TODO: Реализовать отображение схемы базы данных (дополнительное требование)
    """
    pass


# ============================================================
# ГЛАВНАЯ ФУНКЦИЯ
# ============================================================


def main():

    st.title("EnglishCard - Изучай английский с удовольствием!")

    # TODO: Инициализация БД
    init_database()

    # TODO: Боковая панель с авторизацией
    render_sidebar()

    # TODO: Основной контент в зависимости от авторизации
    if st.session_state.user_id:
        # Создание вкладок
        tab1, tab2, tab3, tab4 = st.tabs(
            ["📖 Изучение", "➕ Добавить слово", "🗑️ Удалить слово", "📊 Статистика"]
        )
        with tab1:
            render_study_tab()
        with tab2:
            render_add_word_tab()
        with tab3:
            render_delete_word_tab()
        with tab4:
            render_statistics_tab(st.session_state.user_id)
        
        with st.expander("Схема Базы Данных"):
            try:
                image = Image.open('scheme.png') # Замените на вашу картинку
                st.image(image, caption='БД приложения', width="content")
            except FileNotFoundError:
                st.error("Файл изображения не найден. Пожалуйста, добавьте 'scheme.png'")

    else:
        st.write(
            """Привет 👋 Давай попрактикуемся в английском языке. Тренировки можешь проходить в удобном для себя темпе.

    У тебя есть возможность использовать тренажёр, как конструктор, и собирать свою собственную базу для обучения. Для этого воспрользуйся инструментами:
        - добавить слово ➕,
        - удалить слово 🗑️.
    
    Ну что, начнём?
    """
        )
        pass


if __name__ == "__main__":
    main()
