-- ============================================================================
-- Control de Clases y Pagos - Esquema PostgreSQL para Supabase
-- Moneda: COP (Pesos Colombianos) | Zona horaria: America/Bogota
-- ============================================================================

-- 1. Extensiones requeridas
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS unaccent;

-- 2. Función auxiliar inmutable para normalizar nombres y evitar duplicados
CREATE OR REPLACE FUNCTION public.normalizar_nombre(texto TEXT)
RETURNS TEXT
LANGUAGE sql
IMMUTABLE
AS $$
    SELECT lower(regexp_replace(trim(unaccent(coalesce(texto, ''))), '\s+', ' ', 'g'));
$$;

-- 3. Lista blanca de usuarios autorizados (mamá e hijo/a)
CREATE TABLE IF NOT EXISTS public.usuarios_autorizados (
    email TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    fecha_creacion TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_usuario_email_valido CHECK (email = lower(trim(email)) AND position('@' IN email) > 1)
);

CREATE OR REPLACE FUNCTION public.es_usuario_autorizado()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT auth.role() = 'authenticated'
       AND EXISTS (
           SELECT 1
           FROM public.usuarios_autorizados ua
           WHERE ua.email = lower(coalesce(auth.jwt() ->> 'email', ''))
             AND ua.activo = TRUE
       );
$$;

-- 4. Tabla: estudiantes
CREATE TABLE IF NOT EXISTS public.estudiantes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nombre TEXT NOT NULL,
    nombre_normalizado TEXT GENERATED ALWAYS AS (public.normalizar_nombre(nombre)) STORED,
    precio_hora NUMERIC(12, 2) NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    fecha_creacion TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_estudiante_nombre_no_vacio CHECK (char_length(trim(nombre)) > 0),
    CONSTRAINT chk_estudiante_precio_positivo CHECK (precio_hora > 0),
    CONSTRAINT uq_estudiante_nombre_normalizado UNIQUE (nombre_normalizado)
);

-- 5. Tabla: clases
-- Cada clase conserva una copia histórica de precio_hora al momento de registrarse.
CREATE TABLE IF NOT EXISTS public.clases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    estudiante_id UUID NOT NULL REFERENCES public.estudiantes(id) ON DELETE RESTRICT,
    fecha DATE NOT NULL,
    precio_hora NUMERIC(12, 2) NOT NULL,
    horas NUMERIC(6, 2) NOT NULL,
    total NUMERIC(12, 2) NOT NULL,
    fecha_creacion TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    fecha_actualizacion TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_clase_precio_positivo CHECK (precio_hora > 0),
    CONSTRAINT chk_clase_horas_positivas CHECK (horas > 0),
    CONSTRAINT chk_clase_total_consistente CHECK (total = ROUND(precio_hora * horas, 2))
);

-- 6. Tabla: pagos
-- Cada abono o pago completo es un movimiento independiente e inmutable respecto al valor original de la clase.
CREATE TABLE IF NOT EXISTS public.pagos (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    clase_id UUID NOT NULL REFERENCES public.clases(id) ON DELETE RESTRICT,
    valor NUMERIC(12, 2) NOT NULL,
    fecha_pago DATE NOT NULL,
    observaciones TEXT,
    idempotency_key UUID UNIQUE,
    fecha_creacion TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_pago_valor_positivo CHECK (valor > 0)
);

-- 7. Índices para búsquedas frecuentes y orden cronológico
CREATE INDEX IF NOT EXISTS idx_estudiantes_activo
    ON public.estudiantes (activo, nombre);

CREATE INDEX IF NOT EXISTS idx_clases_estudiante_fecha
    ON public.clases (estudiante_id, fecha ASC, fecha_creacion ASC);

CREATE INDEX IF NOT EXISTS idx_clases_fecha
    ON public.clases (fecha ASC);

CREATE INDEX IF NOT EXISTS idx_pagos_clase_id
    ON public.pagos (clase_id, fecha_pago ASC, fecha_creacion ASC);

CREATE INDEX IF NOT EXISTS idx_pagos_fecha_pago
    ON public.pagos (fecha_pago ASC);

-- 8. Triggers de integridad y consistencia
CREATE OR REPLACE FUNCTION public.fn_clases_before_write()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_total_pagado NUMERIC(12, 2);
BEGIN
    NEW.total := ROUND(NEW.precio_hora * NEW.horas, 2);

    IF TG_OP = 'UPDATE' THEN
        SELECT COALESCE(SUM(p.valor), 0)
        INTO v_total_pagado
        FROM public.pagos p
        WHERE p.clase_id = NEW.id;

        IF v_total_pagado > NEW.total THEN
            RAISE EXCEPTION 'No se puede modificar la clase: los pagos registrados ($%) superan el nuevo total ($%).',
                v_total_pagado, NEW.total;
        END IF;

        NEW.fecha_actualizacion := NOW();
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_clases_before_write ON public.clases;
CREATE TRIGGER trg_clases_before_write
BEFORE INSERT OR UPDATE ON public.clases
FOR EACH ROW
EXECUTE FUNCTION public.fn_clases_before_write();

CREATE OR REPLACE FUNCTION public.fn_pagos_before_insert()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_total_clase NUMERIC(12, 2);
    v_pagado_actual NUMERIC(12, 2);
BEGIN
    -- Bloquea la fila de la clase para evitar condiciones de carrera en pagos concurrentes
    SELECT c.total
    INTO v_total_clase
    FROM public.clases c
    WHERE c.id = NEW.clase_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'La clase especificada no existe.';
    END IF;

    SELECT COALESCE(SUM(p.valor), 0)
    INTO v_pagado_actual
    FROM public.pagos p
    WHERE p.clase_id = NEW.clase_id;

    IF v_pagado_actual + NEW.valor > v_total_clase THEN
        RAISE EXCEPTION 'El pago ($%) supera el saldo pendiente ($%) de esta clase.',
            NEW.valor, (v_total_clase - v_pagado_actual);
    END IF;

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_pagos_before_insert ON public.pagos;
CREATE TRIGGER trg_pagos_before_insert
BEFORE INSERT ON public.pagos
FOR EACH ROW
EXECUTE FUNCTION public.fn_pagos_before_insert();

-- 9. Vista consolidada de las 7 columnas visibles + metadatos para filtros
CREATE OR REPLACE VIEW public.v_clases_resumen
WITH (security_invoker = true) AS
SELECT
    c.id AS clase_id,
    c.estudiante_id,
    e.nombre,
    e.activo AS estudiante_activo,
    c.precio_hora,
    c.horas,
    c.fecha,
    c.total,
    COALESCE(p.total_pagado, 0)::NUMERIC(12, 2) AS total_pagado,
    CASE
        WHEN COALESCE(p.total_pagado, 0) >= c.total THEN 'Sí'
        WHEN COALESCE(p.total_pagado, 0) = 0 THEN 'No'
        ELSE 'Pendiente'
    END AS pago,
    (c.total - COALESCE(p.total_pagado, 0))::NUMERIC(12, 2) AS valor_pendiente,
    c.fecha_creacion,
    c.fecha_actualizacion
FROM public.clases c
INNER JOIN public.estudiantes e
    ON e.id = c.estudiante_id
LEFT JOIN (
    SELECT clase_id, SUM(valor) AS total_pagado
    FROM public.pagos
    GROUP BY clase_id
) p
    ON p.clase_id = c.id;

-- 10. Funciones transaccionales (RPC) para operaciones críticas
CREATE OR REPLACE FUNCTION public.registrar_clase_con_pago(
    p_estudiante_id UUID,
    p_fecha DATE,
    p_horas NUMERIC,
    p_pago_inicial NUMERIC DEFAULT 0,
    p_fecha_pago DATE DEFAULT NULL,
    p_observaciones TEXT DEFAULT NULL,
    p_idempotency_key UUID DEFAULT NULL
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY INVOKER
AS $$
DECLARE
    v_precio_hora NUMERIC(12, 2);
    v_activo BOOLEAN;
    v_total NUMERIC(12, 2);
    v_clase_id UUID;
    v_pago_id UUID;
BEGIN
    IF p_horas IS NULL OR p_horas <= 0 THEN
        RAISE EXCEPTION 'Las horas deben ser mayores a cero.';
    END IF;

    IF p_pago_inicial IS NULL OR p_pago_inicial < 0 THEN
        RAISE EXCEPTION 'El pago inicial no puede ser negativo.';
    END IF;

    SELECT precio_hora, activo
    INTO v_precio_hora, v_activo
    FROM public.estudiantes
    WHERE id = p_estudiante_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Estudiante no encontrado.';
    END IF;

    IF NOT v_activo THEN
        RAISE EXCEPTION 'No se puede registrar una clase para un estudiante inactivo.';
    END IF;

    v_total := ROUND(v_precio_hora * p_horas, 2);

    IF p_pago_inicial > v_total THEN
        RAISE EXCEPTION 'El pago inicial ($%) supera el total de la clase ($%).', p_pago_inicial, v_total;
    END IF;

    INSERT INTO public.clases (estudiante_id, fecha, precio_hora, horas, total)
    VALUES (p_estudiante_id, p_fecha, v_precio_hora, p_horas, v_total)
    RETURNING id INTO v_clase_id;

    IF p_pago_inicial > 0 THEN
        INSERT INTO public.pagos (clase_id, valor, fecha_pago, observaciones, idempotency_key)
        VALUES (
            v_clase_id,
            p_pago_inicial,
            COALESCE(p_fecha_pago, p_fecha),
            COALESCE(NULLIF(trim(p_observaciones), ''), 'Pago inicial al registrar clase'),
            p_idempotency_key
        )
        RETURNING id INTO v_pago_id;
    END IF;

    RETURN jsonb_build_object(
        'clase_id', v_clase_id,
        'pago_id', v_pago_id,
        'precio_hora', v_precio_hora,
        'total', v_total,
        'pago_inicial', p_pago_inicial,
        'valor_pendiente', v_total - p_pago_inicial
    );
END;
$$;

CREATE OR REPLACE FUNCTION public.registrar_pago(
    p_clase_id UUID,
    p_valor NUMERIC,
    p_fecha_pago DATE,
    p_observaciones TEXT DEFAULT NULL,
    p_idempotency_key UUID DEFAULT NULL,
    p_aplicar_excedente BOOLEAN DEFAULT FALSE
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY INVOKER
AS $$
DECLARE
    v_existente RECORD;
    v_clase RECORD;
    v_pagado_actual NUMERIC(12, 2);
    v_saldo_clase NUMERIC(12, 2);
    v_restante NUMERIC(12, 2);
    v_abono NUMERIC(12, 2);
    v_otra RECORD;
    v_pagos_creados JSONB := '[]'::JSONB;
    v_pago_id UUID;
BEGIN
    IF p_valor IS NULL OR p_valor <= 0 THEN
        RAISE EXCEPTION 'El valor del pago debe ser mayor a cero.';
    END IF;

    -- Protección contra doble envío desde celular
    IF p_idempotency_key IS NOT NULL THEN
        SELECT id, clase_id, valor
        INTO v_existente
        FROM public.pagos
        WHERE idempotency_key = p_idempotency_key;

        IF FOUND THEN
            RETURN jsonb_build_object(
                'duplicado_evitado', TRUE,
                'pago_id', v_existente.id,
                'clase_id', v_existente.clase_id,
                'valor', v_existente.valor
            );
        END IF;
    END IF;

    SELECT id, estudiante_id, total
    INTO v_clase
    FROM public.clases
    WHERE id = p_clase_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Clase no encontrada.';
    END IF;

    SELECT COALESCE(SUM(valor), 0)
    INTO v_pagado_actual
    FROM public.pagos
    WHERE clase_id = p_clase_id;

    v_saldo_clase := v_clase.total - v_pagado_actual;

    IF v_saldo_clase <= 0 THEN
        RAISE EXCEPTION 'Esta clase ya está completamente pagada.';
    END IF;

    IF p_valor > v_saldo_clase AND NOT p_aplicar_excedente THEN
        RAISE EXCEPTION 'El pago ($%) supera el saldo pendiente de la clase ($%). Confirma si deseas aplicar el excedente ($%) a otras clases pendientes.',
            p_valor, v_saldo_clase, (p_valor - v_saldo_clase);
    END IF;

    -- Aplicar primero a la clase seleccionada
    v_abono := LEAST(p_valor, v_saldo_clase);
    INSERT INTO public.pagos (clase_id, valor, fecha_pago, observaciones, idempotency_key)
    VALUES (p_clase_id, v_abono, p_fecha_pago, NULLIF(trim(p_observaciones), ''), p_idempotency_key)
    RETURNING id INTO v_pago_id;

    v_pagos_creados := v_pagos_creados || jsonb_build_object('pago_id', v_pago_id, 'clase_id', p_clase_id, 'valor', v_abono);
    v_restante := p_valor - v_abono;

    -- Si hay excedente confirmado, aplicarlo cronológicamente a otras clases pendientes del estudiante
    IF v_restante > 0 THEN
        FOR v_otra IN
            SELECT c.id, (c.total - COALESCE(SUM(p.valor), 0)) AS saldo
            FROM public.clases c
            LEFT JOIN public.pagos p ON p.clase_id = c.id
            WHERE c.estudiante_id = v_clase.estudiante_id
              AND c.id <> p_clase_id
            GROUP BY c.id, c.fecha, c.fecha_creacion
            HAVING (c.total - COALESCE(SUM(p.valor), 0)) > 0
            ORDER BY c.fecha ASC, c.fecha_creacion ASC
        LOOP
            EXIT WHEN v_restante <= 0;
            v_abono := LEAST(v_restante, v_otra.saldo);
            INSERT INTO public.pagos (clase_id, valor, fecha_pago, observaciones)
            VALUES (
                v_otra.id,
                v_abono,
                p_fecha_pago,
                COALESCE(NULLIF(trim(p_observaciones), '') || ' (excedente aplicado)', 'Excedente aplicado automáticamente')
            )
            RETURNING id INTO v_pago_id;

            v_pagos_creados := v_pagos_creados || jsonb_build_object('pago_id', v_pago_id, 'clase_id', v_otra.id, 'valor', v_abono);
            v_restante := v_restante - v_abono;
        END LOOP;

        IF v_restante > 0 THEN
            RAISE EXCEPTION 'Quedó un excedente sin asignar de $% porque el estudiante no tiene más clases pendientes.', v_restante;
        END IF;
    END IF;

    RETURN jsonb_build_object(
        'duplicado_evitado', FALSE,
        'pagos_creados', v_pagos_creados
    );
END;
$$;

-- 11. Seguridad: Row Level Security (RLS)
ALTER TABLE public.usuarios_autorizados ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.estudiantes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.clases ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pagos ENABLE ROW LEVEL SECURITY;

-- Solo lectura de su propio estado en usuarios_autorizados
DROP POLICY IF EXISTS "usuarios_autorizados_select_self" ON public.usuarios_autorizados;
CREATE POLICY "usuarios_autorizados_select_self"
    ON public.usuarios_autorizados
    FOR SELECT
    TO authenticated
    USING (email = lower(coalesce(auth.jwt() ->> 'email', '')));

-- Estudiantes: solo usuarios autorizados
DROP POLICY IF EXISTS "estudiantes_autorizados_all" ON public.estudiantes;
CREATE POLICY "estudiantes_autorizados_all"
    ON public.estudiantes
    FOR ALL
    TO authenticated
    USING (public.es_usuario_autorizado())
    WITH CHECK (public.es_usuario_autorizado());

-- Clases: solo usuarios autorizados (sin DELETE directo para preservar historial)
DROP POLICY IF EXISTS "clases_autorizados_select" ON public.clases;
CREATE POLICY "clases_autorizados_select"
    ON public.clases FOR SELECT TO authenticated
    USING (public.es_usuario_autorizado());

DROP POLICY IF EXISTS "clases_autorizados_insert" ON public.clases;
CREATE POLICY "clases_autorizados_insert"
    ON public.clases FOR INSERT TO authenticated
    WITH CHECK (public.es_usuario_autorizado());

DROP POLICY IF EXISTS "clases_autorizados_update" ON public.clases;
CREATE POLICY "clases_autorizados_update"
    ON public.clases FOR UPDATE TO authenticated
    USING (public.es_usuario_autorizado())
    WITH CHECK (public.es_usuario_autorizado());

-- Pagos: solo usuarios autorizados (sin UPDATE/DELETE directo para auditoría)
DROP POLICY IF EXISTS "pagos_autorizados_select" ON public.pagos;
CREATE POLICY "pagos_autorizados_select"
    ON public.pagos FOR SELECT TO authenticated
    USING (public.es_usuario_autorizado());

DROP POLICY IF EXISTS "pagos_autorizados_insert" ON public.pagos;
CREATE POLICY "pagos_autorizados_insert"
    ON public.pagos FOR INSERT TO authenticated
    WITH CHECK (public.es_usuario_autorizado());