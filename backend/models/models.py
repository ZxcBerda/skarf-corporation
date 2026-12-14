"""SQLAlchemy models for the local SkarfNet workspace."""
from datetime import datetime, timezone
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

def now(): return datetime.now(timezone.utc)
class Base(DeclarativeBase): pass
class Investigation(Base):
    __tablename__='investigations'
    id:Mapped[int]=mapped_column(primary_key=True); name:Mapped[str]=mapped_column(String(120)); description:Mapped[str]=mapped_column(Text,default=''); status:Mapped[str]=mapped_column(String(20),default='active'); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now); updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,onupdate=now)
class Search(Base):
    __tablename__='searches'
    id:Mapped[int]=mapped_column(primary_key=True); kind:Mapped[str]=mapped_column(String(20)); query:Mapped[str]=mapped_column(String(500)); investigation_id:Mapped[int|None]=mapped_column(ForeignKey('investigations.id',ondelete='SET NULL'),nullable=True); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now); results:Mapped[list['Entity']]=relationship(back_populates='search',cascade='all, delete-orphan')
class Entity(Base):
    __tablename__='entities'
    id:Mapped[int]=mapped_column(primary_key=True); search_id:Mapped[int]=mapped_column(ForeignKey('searches.id',ondelete='CASCADE')); kind:Mapped[str]=mapped_column(String(20)); value:Mapped[str]=mapped_column(String(1000)); title:Mapped[str]=mapped_column(String(500)); summary:Mapped[str]=mapped_column(Text); source_name:Mapped[str]=mapped_column(String(120)); url:Mapped[str]=mapped_column(String(2000)); confidence:Mapped[float]=mapped_column(Float,default=50); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now); search:Mapped[Search]=relationship(back_populates='results')
class Link(Base):
    __tablename__='links'
    id:Mapped[int]=mapped_column(primary_key=True); url:Mapped[str]=mapped_column(String(2000)); label:Mapped[str]=mapped_column(String(300),default=''); kind:Mapped[str]=mapped_column(String(30),default='browser'); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class PrivacyLog(Base):
    __tablename__='privacy_logs'
    id:Mapped[int]=mapped_column(primary_key=True); summary:Mapped[str]=mapped_column(String(500)); created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
