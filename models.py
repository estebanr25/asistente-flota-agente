"""
SQLAlchemy ORM models for Transportes Demo SAS.

Design note — switching databases:
    Only DATABASE_URL in .env needs to change.  Examples:
      SQL Server:  mssql+pyodbc://user:pass@host/db?driver=ODBC+Driver+17+for+SQL+Server
                   pip install pyodbc
      PostgreSQL:  postgresql+psycopg2://user:pass@host/db
                   pip install psycopg2-binary
    No model code changes required because SQLAlchemy abstracts the SQL dialect.
    The only exception would be SQLite-specific types (e.g. JSON, UUID) that need
    an explicit type map — none are used here.
"""
from datetime import datetime

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, relationship

import config


class Base(DeclarativeBase):
    pass


class Driver(Base):
    __tablename__ = "conductores"

    id                 = Column(Integer, primary_key=True, autoincrement=True)
    nombre             = Column(String(120), nullable=False)
    # PII — masked by security.mask_pii() before any text reaches the LLM
    cedula             = Column(String(12), nullable=False, unique=True)
    telefono           = Column(String(15), nullable=False)
    categoria_licencia = Column(String(5),  nullable=False)   # C1, C2, C3
    fecha_vinculacion  = Column(Date,       nullable=False)
    estado             = Column(String(20), nullable=False, default="activo")  # activo | inactivo

    vehiculos = relationship("Vehicle", back_populates="conductor")


class Vehicle(Base):
    __tablename__ = "vehiculos"

    placa                = Column(String(6), primary_key=True)   # e.g. ABC123
    marca                = Column(String(50),  nullable=False)
    modelo               = Column(Integer,     nullable=False)   # year
    tipo                 = Column(String(30),  nullable=False)   # camion | tractomula | furgon | volqueta
    capacidad_ton        = Column(Float,       nullable=False)
    conductor_id         = Column(Integer, ForeignKey("conductores.id"), nullable=True)
    ultimo_mantenimiento = Column(Date,        nullable=True)
    estado               = Column(String(20),  nullable=False, default="activo")  # activo | en_mantenimiento | inactivo

    conductor  = relationship("Driver",    back_populates="vehiculos")
    viajes     = relationship("Trip",      back_populates="vehiculo")
    novedades  = relationship("Incident",  back_populates="vehiculo")


class Trip(Base):
    __tablename__ = "viajes"

    id                = Column(Integer, primary_key=True, autoincrement=True)
    placa             = Column(String(6), ForeignKey("vehiculos.placa"), nullable=False)
    conductor_id      = Column(Integer,   ForeignKey("conductores.id"),  nullable=False)
    origen            = Column(String(100), nullable=False)
    destino           = Column(String(100), nullable=False)
    fecha_salida      = Column(DateTime, nullable=False)
    fecha_llegada     = Column(DateTime, nullable=True)
    carga_descripcion = Column(String(200), nullable=True)
    carga_ton         = Column(Float,    nullable=False)
    estado            = Column(String(20), nullable=False, default="en_curso")  # en_curso | completado | cancelado

    vehiculo = relationship("Vehicle", back_populates="viajes")


class Incident(Base):
    __tablename__ = "novedades"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    placa       = Column(String(6), ForeignKey("vehiculos.placa"), nullable=False)
    tipo        = Column(String(20),  nullable=False)   # mecanico | accidente | multa | robo | otro
    descripcion = Column(String(500), nullable=False)
    prioridad   = Column(String(10),  nullable=False)   # baja | media | alta | critica
    fecha       = Column(DateTime,    nullable=False, default=datetime.utcnow)
    estado      = Column(String(20),  nullable=False, default="abierta")  # abierta | en_proceso | cerrada
    creado_por  = Column(String(50),  nullable=False, default="sistema")

    vehiculo = relationship("Vehicle", back_populates="novedades")


# ---------------------------------------------------------------------------
# Engine / session helpers
# ---------------------------------------------------------------------------

def get_engine():
    return create_engine(config.DATABASE_URL, echo=False)


def get_session() -> Session:
    return Session(get_engine())


def create_tables():
    Base.metadata.create_all(get_engine())
