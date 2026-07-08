import json
import enum
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Float, Text, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker, relationship

DATABASE_URL = "sqlite:///./vagas.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Vaga(Base):
    __tablename__ = "vagas"

    id = Column(Integer, primary_key=True, index=True)
    titulo = Column(String, index=True)
    empresa = Column(String, index=True)
    localidade = Column(String)
    descricao = Column(Text)
    url = Column(String, unique=True)
    fonte = Column(String)
    status = Column(String, default="nova")
    keyword_busca = Column(String)
    salario = Column(String, nullable=True)

    score_match = Column(Float, nullable=True)
    score_tecnico = Column(Float, nullable=True)
    keywords_candidato = Column(Text, nullable=True)
    keywords_vaga = Column(Text, nullable=True)
    gaps_skills = Column(Text, nullable=True)
    summary_ia = Column(Text, nullable=True)
    dica_abordagem = Column(Text, nullable=True)

    data_encontrada = Column(DateTime, default=datetime.utcnow)
    data_analise = Column(DateTime, nullable=True)
    data_candidatura = Column(DateTime, nullable=True)
    observacoes = Column(Text, nullable=True)
    proximo_passo = Column(String, nullable=True)

    materiais = relationship("MaterialGerado", back_populates="vaga", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "titulo": self.titulo,
            "empresa": self.empresa,
            "localidade": self.localidade,
            "descricao": self.descricao,
            "url": self.url,
            "fonte": self.fonte,
            "status": self.status,
            "keyword_busca": self.keyword_busca,
            "salario": self.salario,
            "score_match": self.score_match,
            "score_tecnico": self.score_tecnico,
            "keywords_candidato": json.loads(self.keywords_candidato) if self.keywords_candidato else [],
            "keywords_vaga": json.loads(self.keywords_vaga) if self.keywords_vaga else [],
            "gaps_skills": json.loads(self.gaps_skills) if self.gaps_skills else [],
            "summary_ia": self.summary_ia,
            "dica_abordagem": self.dica_abordagem,
            "data_encontrada": self.data_encontrada.isoformat() if self.data_encontrada else None,
            "data_analise": self.data_analise.isoformat() if self.data_analise else None,
            "data_candidatura": self.data_candidatura.isoformat() if self.data_candidatura else None,
            "observacoes": self.observacoes,
            "proximo_passo": self.proximo_passo,
        }


class MaterialGerado(Base):
    __tablename__ = "materiais_gerados"

    id = Column(Integer, primary_key=True, index=True)
    vaga_id = Column(Integer, ForeignKey("vagas.id"))
    summary_personalizado = Column(Text)
    mensagem_linkedin = Column(Text)
    email_assunto = Column(String)
    email_corpo = Column(Text)
    data_geracao = Column(DateTime, default=datetime.utcnow)

    vaga = relationship("Vaga", back_populates="materiais")

    def to_dict(self):
        return {
            "id": self.id,
            "vaga_id": self.vaga_id,
            "summary_personalizado": self.summary_personalizado,
            "mensagem_linkedin": self.mensagem_linkedin,
            "email_assunto": self.email_assunto,
            "email_corpo": self.email_corpo,
            "data_geracao": self.data_geracao.isoformat() if self.data_geracao else None,
        }


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables():
    Base.metadata.create_all(bind=engine)
