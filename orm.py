from datetime import datetime, UTC
import json

from sqlalchemy import (
    Column,
    Integer,
    String,
    ForeignKey,
    DateTime,
    UniqueConstraint,
    and_,
    inspect,
    create_engine,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker


Base = declarative_base()

# строка подключения
DSN = "postgresql://postgres:password@localhost:5432/english_app_db"


def get_engine():
    return create_engine(DSN)

def get_session():
    Session = sessionmaker(bind=get_engine())
    return Session()


def create_tables():
    engine = get_engine()

    inspector = inspect(engine)

    # Проверка наличие таблицы

    if not inspector.has_table("users"):
        # создаёт ВСЕ таблицы из Base
        Base.metadata.create_all(engine)
        # заполняет данными
        insert_data(engine)


def insert_data(engine):
    session = get_session()
    with open("test_data.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    try:
        for item in data:
            # Создание объекта модели
            word = CommonWord(
                russian_word=item["russian_word"], english_word=item["english_word"]
            )
            session.add(word)

        # Фиксация изменений
        session.commit()
    except Exception as e:
        session.rollback()
        print(f"Ошибка: {e}")
    finally:
        session.close()


def update_learning_stat(
    session_user_id, *, common_word=None, user_word=None, is_correct=False
):
    session = get_session()
    if (common_word is None) == (user_word is None):
        raise ValueError("Укажи либо common_word, либо user_word")

    try:
        query = session.query(LearningStat).filter_by(user_id=session_user_id)

        if common_word:
            stat = query.filter_by(common_word_id=common_word.id).first()
        else:
            stat = query.filter_by(user_word_id=user_word.id).first()

        if not stat:
            stat = LearningStat(
                user_id=session_user_id,
                common_word_id=common_word.id if common_word else None,
                user_word_id=user_word.id if user_word else None,
                total_attempts=0,
                correct_answers=0,
            )
            session.add(stat)

        stat.total_attempts = (stat.total_attempts or 0) + 1

        if is_correct:
            stat.correct_answers = (stat.correct_answers or 0) + 1

        stat.last_reviewed = datetime.utcnow()

        session.commit()
        return stat

    except Exception:
        session.rollback()
        raise


# ----------------------
# USERS
# ----------------------
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, nullable=False)

    learning_stats = relationship(
        "LearningStat", back_populates="user", cascade="all, delete-orphan"
    )

    user_words = relationship(
        "UserWord", back_populates="user", cascade="all, delete-orphan"
    )


# ----------------------
# COMMON WORDS
# ----------------------
class CommonWord(Base):
    __tablename__ = "common_words"

    id = Column(Integer, primary_key=True)
    russian_word = Column(String, nullable=False)
    english_word = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    learning_stats = relationship("LearningStat", back_populates="common_word")

    def update_stats(self, user_id, is_correct: bool):
        return update_learning_stat(user_id, common_word=self, is_correct=is_correct)

    def __eq__(self, other):
        return self.id == other.id and isinstance(other, CommonWord)


# ----------------------
# USER WORDS
# ----------------------
class UserWord(Base):
    __tablename__ = "user_words"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    russian_word = Column(String, nullable=False)
    english_word = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="user_words")

    learning_stats = relationship(
        "LearningStat",
        back_populates="user_word",
        passive_deletes=True
    )

    def update_stats(self, user_id, is_correct: bool):
        return update_learning_stat(user_id, user_word=self, is_correct=is_correct)

    def delete(self):
        try:
            session = get_session()
            session.delete(self)
            session.commit()
        except Exception:
            session.rollback()
            raise

    def __eq__(self, other):
        return self.id == other.id and isinstance(other, UserWord)


# ----------------------
# LEARNING STATS
# ----------------------
class LearningStat(Base):
    __tablename__ = "learning_stats"

    id = Column(Integer, primary_key=True)

    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    user_word_id = Column(
        Integer,
        ForeignKey("user_words.id", ondelete="CASCADE"),
        nullable=True
    )

    common_word_id = Column(
        Integer,
        ForeignKey("common_words.id", ondelete="CASCADE"),
        nullable=True
    )

    correct_answers = Column(Integer, default=0)
    total_attempts = Column(Integer, default=0)
    last_reviewed = Column(DateTime)

    user = relationship("User", back_populates="learning_stats")

    common_word = relationship("CommonWord", back_populates="learning_stats")

    user_word = relationship("UserWord", back_populates="learning_stats")
