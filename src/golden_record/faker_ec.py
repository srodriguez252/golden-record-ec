"""Proveedor de Faker con datos de Ecuador

Faker no incluye un locale es_EC, así que este proveedor aporta lo necesario para
que los datos sintéticos se parezcan a los de un registro social ecuatoriano:
apellidos y nombres frecuentes (con su distribución sesgada, que es lo que genera
homónimos), provincias con su código de cédula, cantones, nomenclatura de calles
de Quito y celulares 09XXXXXXXX

Uso:
    fake = Faker("es")
    fake.add_provider(ProveedorEcuador)
    fake.seed_instance(42)
    fake.apellido_ec()
"""
from __future__ import annotations

from faker.providers import BaseProvider

# Ordenados aproximadamente por frecuencia: el peso decrece (Zipf), así los
# primeros salen mucho más que los últimos y aparecen homónimos de forma natural
APELLIDOS = [
    "Zambrano", "Vera", "Mendoza", "Cedeño", "Chávez", "Pérez", "López", "García",
    "Rodríguez", "Sánchez", "Moreira", "Macías", "Torres", "Morales", "Castillo",
    "Rivera", "Ramírez", "Gómez", "Guamán", "Quishpe", "Reyes", "Muñoz", "Herrera",
    "Andrade", "Ortiz", "Jiménez", "Vargas", "Romero", "Suárez", "Espinoza",
    "Salazar", "Intriago", "Loor", "Alcívar", "Ponce", "Bravo", "Delgado", "Paredes",
    "Vásquez", "Cevallos", "Jaramillo", "Villacís", "Yánez", "Benítez", "Naranjo",
    "Chicaiza", "Tipán", "Caiza", "Toapanta", "Pilataxi", "Cueva", "Ochoa", "Calle",
    "Guzmán", "Ayala", "Proaño", "Quiñónez", "Valencia", "Arboleda", "Chalá",
    "Montalvo", "Albán", "Viteri", "Carrión", "Sarmiento", "Peñafiel", "Lalama",
    "Altamirano", "Simbaña", "Tituaña", "Lema", "Cando", "Guanoluisa", "Sangucho",
    "De La Torre", "Del Pozo", "De La Cruz", "Del Salto", "De Los Santos",
]

NOMBRES_M = [
    "Juan", "Luis", "Carlos", "José", "Jorge", "Diego", "Andrés", "David", "Pablo",
    "Miguel", "Fernando", "Ángel", "Cristian", "Santiago", "Mateo", "Sebastián",
    "Alejandro", "Darwin", "Byron", "Wilson", "Édgar", "Patricio", "Marco", "Raúl",
    "Fabián", "Kevin", "Bryan", "Jefferson", "Segundo", "Manuel", "Francisco",
    "Esteban", "Joel", "Isaías", "Washington", "Galo", "Hólger", "Iván", "Germán",
]

NOMBRES_F = [
    "María", "Ana", "Rosa", "Carmen", "Gabriela", "Daniela", "Andrea", "Verónica",
    "Diana", "Paola", "Fernanda", "Valeria", "Camila", "Lucía", "Mónica", "Patricia",
    "Jessica", "Karina", "Mayra", "Nathaly", "Doménica", "Sofía", "Martina",
    "Elizabeth", "Alexandra", "Lorena", "Johanna", "Gloria", "Blanca", "Inés",
    "Mercedes", "Tania", "Silvia", "Jéssica", "Belén", "Dayana", "Erika", "Ximena",
]

# código de cédula -> (provincia, [cantones], peso poblacional aproximado)
PROVINCIAS = {
    1: ("Azuay", ["Cuenca", "Gualaceo", "Paute", "Girón"], 5),
    2: ("Bolívar", ["Guaranda", "San Miguel"], 1),
    3: ("Cañar", ["Azogues", "La Troncal", "Cañar"], 1),
    4: ("Carchi", ["Tulcán", "Montúfar"], 1),
    5: ("Cotopaxi", ["Latacunga", "Salcedo", "Pujilí"], 2),
    6: ("Chimborazo", ["Riobamba", "Guano", "Alausí"], 3),
    7: ("El Oro", ["Machala", "Pasaje", "Santa Rosa"], 4),
    8: ("Esmeraldas", ["Esmeraldas", "Quinindé", "Atacames"], 3),
    9: ("Guayas", ["Guayaquil", "Durán", "Daule", "Samborondón", "Milagro"], 25),
    10: ("Imbabura", ["Ibarra", "Otavalo", "Cotacachi"], 3),
    11: ("Loja", ["Loja", "Catamayo", "Macará"], 3),
    12: ("Los Ríos", ["Babahoyo", "Quevedo", "Vinces"], 5),
    13: ("Manabí", ["Portoviejo", "Manta", "Chone", "Jipijapa"], 9),
    14: ("Morona Santiago", ["Macas", "Sucúa"], 1),
    15: ("Napo", ["Tena", "Archidona"], 1),
    16: ("Pastaza", ["Puyo", "Mera"], 1),
    17: ("Pichincha", ["Quito", "Cayambe", "Rumiñahui", "Mejía"], 18),
    18: ("Tungurahua", ["Ambato", "Pelileo", "Baños de Agua Santa"], 3),
    19: ("Zamora Chinchipe", ["Zamora", "Yantzaza"], 1),
    20: ("Galápagos", ["Santa Cruz", "San Cristóbal"], 0.3),
    21: ("Sucumbíos", ["Lago Agrio", "Shushufindi"], 1),
    22: ("Orellana", ["Francisco de Orellana", "Joya de los Sachas"], 1),
    23: ("Santo Domingo de los Tsáchilas", ["Santo Domingo"], 3),
    24: ("Santa Elena", ["Santa Elena", "La Libertad", "Salinas"], 2),
}

CALLES_QUITO = [
    "Av. 10 de Agosto", "Av. Amazonas", "Av. 6 de Diciembre", "Av. Maldonado",
    "Av. Mariscal Sucre", "Av. América", "Av. de la Prensa", "Av. Eloy Alfaro",
    "Av. Napo", "Av. Teniente Hugo Ortiz", "Calle Ambato", "Calle Chimborazo",
    "Av. Simón Bolívar", "Av. Pedro Vicente Maldonado", "Av. Real Audiencia",
]
CALLES_GENERICAS = [
    "Av. 9 de Octubre", "Calle Bolívar", "Calle Sucre", "Av. Olmedo", "Calle Rocafuerte",
    "Av. 25 de Julio", "Calle García Moreno", "Av. Quito", "Calle Montúfar",
    "Av. Las Américas", "Calle Colón", "Av. Universitaria", "Calle Juan Montalvo",
    "Calle Vicente Rocafuerte", "Av. Del Ejército", "Calle Pichincha",
]
TRANSVERSALES = [
    "Colón", "Orellana", "Patria", "Mercadillo", "Rumipamba", "Villalengua",
    "Rocafuerte", "Espejo", "Mejía", "Olmedo", "Junín", "Loja", "Manabí", "Guayas",
]


def _zipf(n: int, s: float = 0.9) -> list[float]:
    return [1 / (rank ** s) for rank in range(1, n + 1)]


class ProveedorEcuador(BaseProvider):
    _peso_apellidos = _zipf(len(APELLIDOS))
    _peso_nombres_m = _zipf(len(NOMBRES_M), 0.8)
    _peso_nombres_f = _zipf(len(NOMBRES_F), 0.8)
    _codigos_prov = list(PROVINCIAS)
    _peso_prov = [PROVINCIAS[c][2] for c in _codigos_prov]

    def apellido_ec(self) -> str:
        return self.generator.random.choices(APELLIDOS, self._peso_apellidos)[0]

    def nombre_ec(self, sexo: str) -> str:
        if sexo == "M":
            return self.generator.random.choices(NOMBRES_M, self._peso_nombres_m)[0]
        return self.generator.random.choices(NOMBRES_F, self._peso_nombres_f)[0]

    def codigo_provincia_ec(self) -> int:
        return self.generator.random.choices(self._codigos_prov, self._peso_prov)[0]

    def provincia_ec(self, codigo: int) -> str:
        return PROVINCIAS[codigo][0]

    def canton_ec(self, codigo: int) -> str:
        cantones = PROVINCIAS[codigo][1]
        # la cabecera provincial concentra la mayoría de la población
        pesos = [3] + [1] * (len(cantones) - 1)
        return self.generator.random.choices(cantones, pesos)[0]

    def direccion_ec(self, canton: str) -> str:
        r = self.generator.random
        if canton == "Quito":
            # nomenclatura de Quito: N/S/E/Oe + cuadra - número
            prefijo = r.choice(["N", "S", "E", "Oe"])
            return (f"{r.choice(CALLES_QUITO)} {prefijo}{r.randint(1, 80)}-{r.randint(1, 250)}"
                    f" y {r.choice(TRANSVERSALES)}")
        return f"{r.choice(CALLES_GENERICAS)} {r.randint(100, 2500)} y {r.choice(TRANSVERSALES)}"

    def celular_ec(self) -> str:
        return "09" + "".join(str(self.generator.random.randint(0, 9)) for _ in range(8))