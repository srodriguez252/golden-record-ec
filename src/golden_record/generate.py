"""Genera la población sintética, los archivos de cada institución y la verdad conocida

Salidas:
  data/raw/lote_{1,2}/{FUENTE}.csv  -> lo que "entrega" cada institución, con sus propias columnas
  data/verdad/personas.parquet       -> la población real (una fila por persona)
  data/verdad/registros.parquet      -> record_id -> person_id + errores inyectados

El pipeline nunca lee data/verdad: solo lo usa evaluate.py para medir precisión y recall
"""
from __future__ import annotations

import random
import unicodedata
from datetime import date, timedelta

import pandas as pd
from faker import Faker

from . import cedula as ced
from . import config as cfg
from .faker_ec import ProveedorEcuador

# Columnas propias de cada institución (el pipeline las mapea a un esquema común)
COLUMNAS_FUENTE = {
    "RC": ["id_registro", "cedula", "nombres", "apellidos", "fecha_nacimiento", "sexo",
           "provincia", "canton", "direccion", "fecha_registro"],
    "MSP": ["id_atencion", "identificacion", "paciente", "fec_nac", "sexo",
            "canton_residencia", "direccion_domicilio", "telefono", "fecha_atencion"],
    "MINEDEC": ["cod_estudiante", "cedula_estudiante", "nombres", "apellidos", "fecha_nac",
                "genero", "canton", "fecha_matricula"],
    "IESS": ["id_afiliacion", "cedula_afiliado", "apellidos", "nombres", "fecha_nacimiento",
             "sexo", "canton", "direccion", "telefono", "fecha_afiliacion"],
    "MTDH": ["id_beneficiario", "num_identificacion", "nombres", "apellidos",
             "fecha_nacimiento", "sexo", "canton", "direccion", "celular", "fecha_registro"],
}


def sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


# ---------------------------------------------------------------------------
# Población
# ---------------------------------------------------------------------------
class GeneradorPoblacion:
    def __init__(self, semilla: int = cfg.SEMILLA):
        self.rng = random.Random(semilla)
        self.fake = Faker("es")
        self.fake.add_provider(ProveedorEcuador)
        self.fake.seed_instance(semilla)
        self.cedulas: set[str] = set()

    def _cedula_unica(self, codigo_prov: int) -> str:
        while True:
            c = ced.generar(self.rng, codigo_prov)
            if c not in self.cedulas:
                self.cedulas.add(c)
                return c

    def _fecha_nacimiento(self) -> date:
        # pirámide poblacional sesgada a jóvenes
        edad = min(int(self.rng.expovariate(1 / 28)), 95)
        nacimiento = cfg.FECHA_FIN_REGISTROS - timedelta(days=edad * 365 + self.rng.randint(0, 364))
        return nacimiento

    def _persona_base(self, i: int) -> dict:
        f = self.fake
        sexo = self.rng.choice("MF")
        prov = f.codigo_provincia_ec()
        canton = f.canton_ec(prov)
        return {
            "person_id": f"P{i:07d}",
            "sexo": sexo,
            "nombre1": f.nombre_ec(sexo),
            "nombre2": f.nombre_ec(sexo) if self.rng.random() < 0.85 else "",
            "apellido1": f.apellido_ec(),
            "apellido2": f.apellido_ec() if self.rng.random() < 0.95 else "",
            "fecha_nacimiento": self._fecha_nacimiento(),
            "cod_provincia": prov,
            "provincia": f.provincia_ec(prov),
            "canton": canton,
            "direccion": f.direccion_ec(canton),
            "telefono": f.celular_ec(),
            "tipo": "normal",
        }

    def generar(self, n: int) -> pd.DataFrame:
        personas: list[dict] = []
        for i in range(n):
            p = self._persona_base(i)
            r = self.rng.random()
            if personas and r < cfg.PROB_HOMONIMO:
                otra = self.rng.choice(personas)
                for k in ("nombre1", "nombre2", "apellido1", "apellido2", "sexo"):
                    p[k] = otra[k]
                if self.rng.random() < cfg.PROB_HOMONIMO_MISMO_ANIO:
                    p["fecha_nacimiento"] = otra["fecha_nacimiento"].replace(
                        month=self.rng.randint(1, 12), day=self.rng.randint(1, 28))
                p["tipo"] = f"homonimo_de:{otra['person_id']}"
            elif personas and r < cfg.PROB_HOMONIMO + cfg.PROB_GEMELO:
                otra = personas[-1]
                for k in ("apellido1", "apellido2", "fecha_nacimiento", "cod_provincia",
                          "provincia", "canton", "direccion"):
                    p[k] = otra[k]
                while p["nombre1"] == otra["nombre1"]:
                    p["nombre1"] = self.fake.nombre_ec(p["sexo"])
                p["tipo"] = f"gemelo_de:{otra['person_id']}"
            elif personas and r < cfg.PROB_HOMONIMO + cfg.PROB_GEMELO + cfg.PROB_HERMANO:
                otra = self.rng.choice(personas[-200:])
                for k in ("apellido1", "apellido2", "cod_provincia", "provincia", "canton",
                          "direccion"):
                    p[k] = otra[k]
                p["tipo"] = f"hermano_de:{otra['person_id']}"
            p["cedula"] = self._cedula_unica(p["cod_provincia"])
            personas.append(p)
        return pd.DataFrame(personas)


# ---------------------------------------------------------------------------
# Inyección de errores
# ---------------------------------------------------------------------------
def _typo(rng: random.Random, palabra: str) -> str:
    if len(palabra) < 3:
        return palabra
    i = rng.randint(1, len(palabra) - 2)
    op = rng.choice(["sustituir", "borrar", "duplicar", "transponer"])
    if op == "sustituir":
        vecinas = {"a": "s", "e": "r", "i": "o", "o": "p", "n": "m", "m": "n", "r": "t",
                   "s": "z", "z": "s", "c": "s", "v": "b", "b": "v", "l": "k", "y": "i"}
        c = palabra[i].lower()
        return palabra[:i] + vecinas.get(c, "a") + palabra[i + 1:]
    if op == "borrar":
        return palabra[:i] + palabra[i + 1:]
    if op == "duplicar":
        return palabra[:i] + palabra[i] + palabra[i:]
    return palabra[:i] + palabra[i + 1] + palabra[i] + palabra[i + 2:]


def _transponer_cedula(rng: random.Random, c: str) -> str:
    for _ in range(10):
        i = rng.randint(2, 8)
        if c[i] != c[i + 1]:
            return c[:i] + c[i + 1] + c[i] + c[i + 2:]
    return c


def _cambiar_digito(rng: random.Random, c: str) -> str:
    i = rng.randint(2, 9)
    nuevo = rng.choice([d for d in "0123456789" if d != c[i]])
    return c[:i] + nuevo + c[i + 1:]


class GeneradorRegistros:
    def __init__(self, personas: pd.DataFrame, semilla: int = cfg.SEMILLA):
        self.personas = personas
        self.rng = random.Random(semilla + 1)
        self.fake = Faker("es")
        self.fake.add_provider(ProveedorEcuador)
        self.fake.seed_instance(semilla + 1)
        self.contadores = {f: 0 for f in cfg.FUENTES}

    def _fecha_registro(self, nacimiento: date, desde: date | None = None) -> date:
        inicio = max(desde or cfg.FECHA_INICIO_REGISTROS, nacimiento)
        dias = (cfg.FECHA_FIN_REGISTROS - inicio).days
        return inicio + timedelta(days=self.rng.randint(0, max(dias, 0)))

    def _registro(self, p: pd.Series, fuente: str, forzar: dict | None = None) -> dict:
        reglas = cfg.FUENTES[fuente]
        rng = self.rng
        errores = [e for e, prob in reglas["errores"].items() if rng.random() < prob]
        forzar = forzar or {}

        # --- cédula
        cedula_txt = p["cedula"]
        if "ced_faltante" in errores:
            cedula_txt = ""
        elif "ced_transposicion" in errores:
            cedula_txt = _transponer_cedula(rng, cedula_txt)
        elif "ced_digito" in errores:
            cedula_txt = _cambiar_digito(rng, cedula_txt)
        if "ced_sin_cero" in errores:
            if cedula_txt.startswith("0"):
                cedula_txt = cedula_txt[1:]          # típico de Excel: se pierde el cero
            else:
                errores.remove("ced_sin_cero")
        if fuente in ("IESS", "MTDH") and cedula_txt and len(cedula_txt) == 10 and rng.random() < 0.3:
            cedula_txt = f"{cedula_txt[:9]}-{cedula_txt[9]}"

        # --- nombres
        n1, n2, a1, a2 = p["nombre1"], p["nombre2"], p["apellido1"], p["apellido2"]
        if "nombre_incompleto" in errores:
            if n2 and rng.random() < 0.5:
                n2 = ""
            elif a2:
                a2 = ""
            else:
                errores.remove("nombre_incompleto")
        if "nombre_typo" in errores:
            candidatos = {"n1": n1, "a1": a1, "a2": a2}
            objetivo = rng.choice([k for k, v in candidatos.items() if v])
            if objetivo == "n1":
                n1 = _typo(rng, n1)
            elif objetivo == "a1":
                a1 = _typo(rng, a1)
            else:
                a2 = _typo(rng, a2)
        nombres = " ".join(x for x in (n1, n2) if x)
        apellidos = " ".join(x for x in (a1, a2) if x)
        if rng.random() < reglas["sin_tildes"]:
            nombres, apellidos = sin_tildes(nombres), sin_tildes(apellidos)
        if "nombre_orden" in errores:
            nombres, apellidos = apellidos, nombres
        if fuente in ("RC", "IESS", "MSP"):
            nombres, apellidos = nombres.upper(), apellidos.upper()

        # --- fecha de nacimiento
        fn: date = p["fecha_nacimiento"]
        if "fecha_dia_mes" in errores:
            if fn.day <= 12 and fn.day != fn.month:
                fn = fn.replace(day=fn.month, month=fn.day)
            else:
                errores.remove("fecha_dia_mes")
        if "fecha_anio" in errores:
            try:
                fn = fn.replace(year=fn.year + rng.choice([-1, 1]))
            except ValueError:  # 29 de febrero
                fn = fn.replace(year=fn.year + 1, day=28)

        # --- contacto
        canton, direccion, telefono = p["canton"], p["direccion"], p["telefono"]
        if "direccion_distinta" in errores:
            direccion = self.fake.direccion_ec(canton)
        if "telefono_distinto" in errores:
            telefono = self.fake.celular_ec()
        if forzar.get("mudanza"):
            prov = self.fake.codigo_provincia_ec()
            canton = self.fake.canton_ec(prov)
            direccion = self.fake.direccion_ec(canton)
            telefono = self.fake.celular_ec()
            errores.append("mudanza")
        if fuente in ("MSP", "MTDH", "IESS") and telefono and rng.random() < 0.2:
            telefono = "+593" + telefono[1:]

        fecha_reg = forzar.get("fecha_registro") or self._fecha_registro(p["fecha_nacimiento"])
        self.contadores[fuente] += 1
        record_id = f"{fuente}-{self.contadores[fuente]:07d}"
        fn_txt = fn.strftime(reglas["formato_fecha"])
        sexo = p["sexo"]

        if fuente == "RC":
            fila = [record_id, cedula_txt, nombres, apellidos, fn_txt, sexo, p["provincia"],
                    canton, direccion, fecha_reg]
        elif fuente == "MSP":
            fila = [record_id, cedula_txt, f"{apellidos} {nombres}".strip(), fn_txt,
                    {"M": "HOMBRE", "F": "MUJER"}[sexo], canton.upper(), direccion, telefono,
                    fecha_reg]
        elif fuente == "MINEDEC":
            fila = [record_id, cedula_txt, nombres, apellidos, fn_txt,
                    {"M": "MASCULINO", "F": "FEMENINO"}[sexo], canton, fecha_reg]
        elif fuente == "IESS":
            fila = [record_id, cedula_txt, apellidos, nombres, fn_txt, sexo, canton.upper(),
                    direccion, telefono, fecha_reg]
        else:  # MTDH
            fila = [record_id, cedula_txt, nombres, apellidos, fn_txt, sexo, canton,
                    direccion, telefono, fecha_reg]

        return {
            "fuente": fuente,
            "fila": dict(zip(COLUMNAS_FUENTE[fuente], fila)),
            "verdad": {"record_id": record_id, "fuente": fuente, "person_id": p["person_id"],
                       "errores": ";".join(sorted(errores)), "fecha_registro": fecha_reg},
        }

    def generar(self) -> list[dict]:
        salida = []
        corte = cfg.FECHA_CORTE_LOTE_1
        for _, p in self.personas.iterrows():
            edad = (cfg.FECHA_FIN_REGISTROS - p["fecha_nacimiento"]).days // 365
            for fuente, reglas in cfg.FUENTES.items():
                emin, emax = reglas["edad"]
                if not (emin <= edad <= emax) or self.rng.random() > reglas["cobertura"]:
                    continue
                salida.append(self._registro(p, fuente))
                if self.rng.random() < reglas["prob_duplicado"]:
                    salida.append(self._registro(p, fuente))
            if self.rng.random() < cfg.PROB_MUDANZA_LOTE_2:
                fecha = corte + timedelta(days=self.rng.randint(0, (cfg.FECHA_FIN_REGISTROS - corte).days))
                salida.append(self._registro(p, "MTDH", {"mudanza": True, "fecha_registro": fecha}))
        return salida


def main(n_personas: int = cfg.N_PERSONAS, semilla: int = cfg.SEMILLA) -> None:
    personas = GeneradorPoblacion(semilla).generar(n_personas)
    registros = GeneradorRegistros(personas, semilla).generar()

    cfg.VERDAD_DIR.mkdir(parents=True, exist_ok=True)
    personas.to_parquet(cfg.VERDAD_DIR / "personas.parquet", index=False)
    verdad = pd.DataFrame([r["verdad"] for r in registros])
    verdad["lote_id"] = (verdad["fecha_registro"] >= cfg.FECHA_CORTE_LOTE_1).map({False: 1, True: 2})
    verdad.to_parquet(cfg.VERDAD_DIR / "registros.parquet", index=False)

    lote_por_id = dict(zip(verdad["record_id"], verdad["lote_id"]))
    for lote in (1, 2):
        carpeta = cfg.RAW_DIR / f"lote_{lote}"
        carpeta.mkdir(parents=True, exist_ok=True)
        for fuente, columnas in COLUMNAS_FUENTE.items():
            filas = [r["fila"] for r in registros
                     if r["fuente"] == fuente and lote_por_id[r["verdad"]["record_id"]] == lote]
            pd.DataFrame(filas, columns=columnas).to_csv(carpeta / f"{fuente}.csv", index=False)

    print(f"Personas: {len(personas):,} | registros: {len(verdad):,} "
          f"(lote 1: {(verdad.lote_id == 1).sum():,}, lote 2: {(verdad.lote_id == 2).sum():,})")
    print(verdad.groupby("fuente").size().to_string())


if __name__ == "__main__":
    main()