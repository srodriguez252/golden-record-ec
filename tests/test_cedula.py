import random

import pytest

from golden_record import cedula as ced


@pytest.mark.parametrize("valida", ["1710034065", "0926687856", "1713175071"])
def test_cedulas_validas_conocidas(valida):
    assert ced.es_valida(valida)


@pytest.mark.parametrize("invalida", [
    "1710034066",   # dígito verificador incorrecto
    "2510034065",   # provincia 25 no existe
    "1760034065",   # tercer dígito 6 = sector público, no persona natural
    "171003406",    # 9 dígitos
    "17100340AB", "", None,
])
def test_cedulas_invalidas(invalida):
    assert not ced.es_valida(invalida)


def test_digito_verificador_ejemplo_del_documento():
    # el ejemplo paso a paso de docs/01-cedula-modulo-10.md
    assert ced.digito_verificador("171003406") == 5


def test_generador_produce_cedulas_validas_de_su_provincia():
    rng = random.Random(1)
    for prov in (1, 9, 17, 24, 30):
        c = ced.generar(rng, prov)
        assert ced.es_valida(c) and int(c[:2]) == prov


def test_modulo_10_detecta_todo_cambio_de_un_digito_despues_de_la_provincia():
    rng = random.Random(7)
    c = ced.generar(rng, 17)
    for i in range(2, 10):
        for d in "0123456789":
            if d != c[i]:
                assert not ced.es_valida(c[:i] + d + c[i + 1:])


def test_modulo_10_no_detecta_todas_las_transposiciones():
    # limitación conocida: por eso luego se compara la cédula con distancia de edición
    rng = random.Random(3)
    no_detectadas = 0
    for _ in range(2000):
        c = ced.generar(rng, 17)
        i = rng.randint(2, 7)
        t = c[:i] + c[i + 1] + c[i] + c[i + 2:]
        if t != c and ced.es_valida(t):
            no_detectadas += 1
    assert no_detectadas > 0
