-- ============================================================
-- FitMind — Schema completo de PostgreSQL + pgvector
-- Ejecutar una sola vez contra tu base de datos PostgreSQL
-- (Supabase, Railway o instancia local)
-- ============================================================

-- Habilitar extensión pgvector (una sola vez por base de datos)
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ============================================================
-- 1. USUARIOS (perfil completo con condiciones médicas)
-- ============================================================
CREATE TABLE IF NOT EXISTS users (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    email           TEXT        NOT NULL UNIQUE,
    password_hash   TEXT        NOT NULL,
    nombre          TEXT        NOT NULL,
    rol             TEXT        NOT NULL DEFAULT 'usuario'
                                CHECK (rol IN ('usuario', 'entrenador')),

    -- Datos físicos
    edad            INTEGER     CHECK (edad BETWEEN 1 AND 120),
    peso_kg         NUMERIC(6,2) CHECK (peso_kg > 0),
    altura_cm       NUMERIC(6,2) CHECK (altura_cm > 0),
    sexo            TEXT        CHECK (sexo IN ('masculino', 'femenino', 'otro')),

    -- Objetivo principal
    objetivo        TEXT        CHECK (objetivo IN (
                                    'bajar peso', 'subir peso', 'mantener peso',
                                    'ganar músculo', 'mejorar resistencia'
                                )),

    -- Condiciones médicas (guardrails clínicos de la IA)
    tiene_hta       BOOLEAN     DEFAULT FALSE,  -- Hipertensión arterial
    tiene_dm2       BOOLEAN     DEFAULT FALSE,  -- Diabetes tipo 2
    tiene_erc       BOOLEAN     DEFAULT FALSE,  -- Enfermedad renal crónica
    tiene_hipotiroidismo BOOLEAN DEFAULT FALSE,
    obesidad        BOOLEAN     DEFAULT FALSE,

    -- Control
    activo          BOOLEAN     DEFAULT TRUE,
    creado_en       TIMESTAMPTZ DEFAULT NOW(),
    actualizado_en  TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- 2. REFRESH TOKENS (para revocación de sesión)
-- ============================================================
CREATE TABLE IF NOT EXISTS refresh_tokens (
    id          UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id     UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash  TEXT        NOT NULL UNIQUE,
    expira_en   TIMESTAMPTZ NOT NULL,
    revocado    BOOLEAN     DEFAULT FALSE,
    creado_en   TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- 3. RELACIÓN ENTRENADOR — CLIENTE
-- ============================================================
CREATE TABLE IF NOT EXISTS trainer_clients (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    trainer_id      UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    client_id       UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    activo          BOOLEAN     DEFAULT TRUE,
    vinculado_en    TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (trainer_id, client_id)
);

CREATE TABLE IF NOT EXISTS trainer_invite_codes (
    id          UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    trainer_id  UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    codigo      TEXT        NOT NULL UNIQUE,
    usado       BOOLEAN     DEFAULT FALSE,
    expira_en   TIMESTAMPTZ NOT NULL,
    creado_en   TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- 4. REGISTRO DE COMIDAS (log diario)
-- ============================================================
CREATE TABLE IF NOT EXISTS food_logs (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id         UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    alimento        TEXT        NOT NULL,
    cantidad_g      NUMERIC(8,2) NOT NULL CHECK (cantidad_g > 0),
    calorias        NUMERIC(8,2) NOT NULL CHECK (calorias >= 0),
    proteinas_g     NUMERIC(8,2) DEFAULT 0 CHECK (proteinas_g >= 0),
    carbohidratos_g NUMERIC(8,2) DEFAULT 0 CHECK (carbohidratos_g >= 0),
    grasas_g        NUMERIC(8,2) DEFAULT 0 CHECK (grasas_g >= 0),
    fecha           DATE        NOT NULL DEFAULT CURRENT_DATE,
    hora            TIME        NOT NULL DEFAULT CURRENT_TIME,
    creado_en       TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- 5. REGISTRO DE EJERCICIOS (log diario)
-- ============================================================
CREATE TABLE IF NOT EXISTS exercise_logs (
    id                  UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id             UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ejercicio           TEXT        NOT NULL,
    series              INTEGER     DEFAULT 0 CHECK (series >= 0),
    repeticiones        INTEGER     DEFAULT 0 CHECK (repeticiones >= 0),
    duracion_min        NUMERIC(6,2) DEFAULT 0 CHECK (duracion_min >= 0),
    calorias_quemadas   NUMERIC(8,2) DEFAULT 0 CHECK (calorias_quemadas >= 0),
    completado          BOOLEAN     DEFAULT TRUE,
    fecha               DATE        NOT NULL DEFAULT CURRENT_DATE,
    creado_en           TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- 6. HISTORIAL DE PESO (tracking de progreso)
-- ============================================================
CREATE TABLE IF NOT EXISTS weight_logs (
    id          UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id     UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    peso_kg     NUMERIC(6,2) NOT NULL CHECK (peso_kg > 0),
    fecha       DATE        NOT NULL DEFAULT CURRENT_DATE,
    creado_en   TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- 7. PLANES SEMANALES (asignados o creados)
-- ============================================================
CREATE TABLE IF NOT EXISTS weekly_plans (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id         UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    assigned_by     UUID        REFERENCES users(id),  -- NULL = autoasignado
    tipo            TEXT        NOT NULL CHECK (tipo IN ('alimentario', 'entrenamiento')),
    titulo          TEXT,
    contenido       JSONB       NOT NULL DEFAULT '{}',
    activo          BOOLEAN     DEFAULT TRUE,
    creado_en       TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- 8. SESIONES DE CHAT (conversaciones con la IA)
-- ============================================================
CREATE TABLE IF NOT EXISTS chat_sessions (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id         UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    titulo          TEXT        DEFAULT 'Nueva conversación',
    creado_en       TIMESTAMPTZ DEFAULT NOW(),
    ultimo_mensaje  TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- 9. MENSAJES DE CHAT (historial persistente)
-- ============================================================
CREATE TABLE IF NOT EXISTS chat_messages (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    session_id      UUID        NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
    role            TEXT        NOT NULL CHECK (role IN ('user', 'assistant', 'tool', 'system')),
    content         TEXT        NOT NULL,
    tool_call_id    TEXT,       -- Para mensajes de role='tool'
    tool_name       TEXT,       -- Nombre de la función ejecutada
    creado_en       TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- 10. CHUNKS DE CONOCIMIENTO (RAG desde PostgreSQL + pgvector)
-- ============================================================
CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id              UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    manual_nombre   TEXT        NOT NULL,   -- "Manual_1_Nutricion", etc.
    chunk_index     INTEGER     NOT NULL,
    contenido       TEXT        NOT NULL,
    embedding       vector(768),            -- multilingual-e5-base = 768 dims
    creado_en       TIMESTAMPTZ DEFAULT NOW()
);

-- Índice HNSW para búsqueda aproximada de alta velocidad (<100ms p95)
CREATE INDEX IF NOT EXISTS knowledge_chunks_embedding_idx
    ON knowledge_chunks
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- ============================================================
-- 11. CACHÉ SEMÁNTICO (evitar llamadas al LLM para preguntas repetidas)
-- ============================================================
CREATE TABLE IF NOT EXISTS semantic_cache (
    id                  UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id             UUID        NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question_hash       TEXT        NOT NULL,           -- SHA256 de la pregunta normalizada
    question_embedding  vector(768),                    -- Para similitud cosena
    respuesta           TEXT        NOT NULL,
    expira_en           TIMESTAMPTZ NOT NULL,
    creado_en           TIMESTAMPTZ DEFAULT NOW()
);

-- Índice HNSW para búsqueda rápida en caché semántico
CREATE INDEX IF NOT EXISTS semantic_cache_embedding_idx
    ON semantic_cache
    USING hnsw (question_embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- Índice por user_id + hash para hits exactos instantáneos
CREATE INDEX IF NOT EXISTS semantic_cache_user_hash_idx
    ON semantic_cache (user_id, question_hash);

-- ============================================================
-- 12. ÍNDICES DE RENDIMIENTO GENERALES
-- ============================================================
CREATE INDEX IF NOT EXISTS food_logs_user_fecha_idx ON food_logs (user_id, fecha);
CREATE INDEX IF NOT EXISTS exercise_logs_user_fecha_idx ON exercise_logs (user_id, fecha);
CREATE INDEX IF NOT EXISTS weight_logs_user_fecha_idx ON weight_logs (user_id, fecha);
CREATE INDEX IF NOT EXISTS chat_messages_session_idx ON chat_messages (session_id, creado_en);
CREATE INDEX IF NOT EXISTS refresh_tokens_user_idx ON refresh_tokens (user_id, revocado);
CREATE INDEX IF NOT EXISTS trainer_clients_trainer_idx ON trainer_clients (trainer_id, activo);

-- ============================================================
-- 13. TRIGGER: actualizar updated_at en users automáticamente
-- ============================================================
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.actualizado_en = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
