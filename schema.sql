PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS usuario (
  id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
  nome TEXT NOT NULL,
  email TEXT NOT NULL UNIQUE,
  perfil TEXT NOT NULL CHECK (perfil IN ('Usuário', 'Técnico')),
  senha_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS categoria (
  id_categoria INTEGER PRIMARY KEY AUTOINCREMENT,
  nome TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS chamado (
  id_chamado INTEGER PRIMARY KEY AUTOINCREMENT,
  titulo TEXT NOT NULL,
  descricao TEXT NOT NULL,
  prioridade TEXT NOT NULL CHECK (prioridade IN ('Baixa','Média','Alta')),
  status TEXT NOT NULL DEFAULT 'Aberto' CHECK (status IN ('Aberto','Em atendimento','Resolvido')),
  data_abertura TEXT NOT NULL,
  id_solicitante INTEGER NOT NULL REFERENCES usuario(id_usuario),
  id_tecnico INTEGER REFERENCES usuario(id_usuario),
  id_categoria INTEGER NOT NULL REFERENCES categoria(id_categoria)
);

CREATE TABLE IF NOT EXISTS comentario (
  id_comentario INTEGER PRIMARY KEY AUTOINCREMENT,
  texto TEXT NOT NULL,
  data TEXT NOT NULL,
  id_chamado INTEGER NOT NULL REFERENCES chamado(id_chamado),
  id_usuario INTEGER NOT NULL REFERENCES usuario(id_usuario)
);

CREATE TABLE IF NOT EXISTS sessoes (
  token TEXT PRIMARY KEY,
  id_usuario INTEGER NOT NULL REFERENCES usuario(id_usuario),
  csrf TEXT NOT NULL,
  validade TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chamado_solicitante ON chamado(id_solicitante);
CREATE INDEX IF NOT EXISTS idx_chamado_status ON chamado(status);
CREATE INDEX IF NOT EXISTS idx_comentario_chamado ON comentario(id_chamado);
