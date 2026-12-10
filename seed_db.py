"""
Populates the database with realistic but entirely fictional data.
Run once:  python seed_db.py

Data volumes:
  - 40 drivers
  - 50 vehicles
  - 200 trips
  - 80 incidents
"""
import os
import random
from datetime import date, datetime, timedelta

from faker import Faker

from models import Driver, Incident, Trip, Vehicle, create_tables, get_session

fake = Faker("es_CO")
random.seed(42)
Faker.seed(42)

# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------

MARCAS = ["Kenworth", "Freightliner", "International", "Volvo", "Mercedes-Benz",
          "Mack", "Scania", "Hino", "JAC", "Fotón"]

TIPOS = ["camion", "tractomula", "furgon", "volqueta"]
TIPO_CAPACIDAD = {
    "camion":      (5.0,  18.0),
    "tractomula":  (20.0, 34.0),
    "furgon":      (2.0,  10.0),
    "volqueta":    (8.0,  22.0),
}

CIUDADES = [
    "Bogotá", "Medellín", "Cali", "Barranquilla", "Cartagena",
    "Bucaramanga", "Pereira", "Manizales", "Ibagué", "Villavicencio",
    "Neiva", "Pasto", "Montería", "Valledupar", "Santa Marta",
    "Cúcuta", "Armenia", "Popayán", "Tunja", "Sincelejo",
]

TIPOS_NOVEDAD = ["mecanico", "accidente", "multa", "robo", "otro"]
PRIORIDADES   = ["baja", "media", "alta", "critica"]

CARGAS = [
    "Cemento a granel", "Acero en barras", "Electrodomésticos",
    "Alimentos no perecederos", "Materiales de construcción",
    "Productos farmacéuticos", "Ropa y textiles", "Maquinaria industrial",
    "Combustible", "Productos agrícolas", "Hierro fundido",
    "Plásticos industriales", "Vidrio templado", "Maderas procesadas",
]


def _random_plate() -> str:
    """Colombian plate: 3 uppercase letters + 3 digits."""
    letters = "".join(random.choices("ABCDEFGHIJKLMNOPQRSTUVWXYZ", k=3))
    digits  = "".join(random.choices("0123456789", k=3))
    return letters + digits


def _random_cedula() -> str:
    """Colombian cédula: 7–10 digits."""
    length = random.randint(7, 10)
    first  = random.choice("123456789")
    rest   = "".join(random.choices("0123456789", k=length - 1))
    return first + rest


def _random_colombian_phone() -> str:
    """Colombian mobile: 3xx-xxx-xxxx (10 digits)."""
    prefix = random.choice(["300", "301", "302", "304", "310", "311",
                             "312", "313", "314", "315", "316", "317",
                             "318", "319", "320", "321", "322", "323"])
    rest = "".join(random.choices("0123456789", k=7))
    return f"{prefix}{rest}"


def _random_date_past(days: int) -> date:
    return date.today() - timedelta(days=random.randint(0, days))


def _random_datetime_past(days: int) -> datetime:
    return datetime.now() - timedelta(
        days=random.randint(0, days),
        hours=random.randint(0, 23),
        minutes=random.randint(0, 59),
    )


# ---------------------------------------------------------------------------
# Seeders
# ---------------------------------------------------------------------------

def seed_drivers(session, n: int = 40) -> list[Driver]:
    drivers = []
    cedulas_used: set[str] = set()

    for _ in range(n):
        cedula = _random_cedula()
        while cedula in cedulas_used:
            cedula = _random_cedula()
        cedulas_used.add(cedula)

        driver = Driver(
            nombre             = fake.name(),
            cedula             = cedula,
            telefono           = _random_colombian_phone(),
            categoria_licencia = random.choice(["C1", "C2", "C3"]),
            fecha_vinculacion  = _random_date_past(2000),
            estado             = random.choices(["activo", "inactivo"], weights=[9, 1])[0],
        )
        session.add(driver)
        drivers.append(driver)

    session.flush()
    return drivers


def seed_vehicles(session, drivers: list[Driver], n: int = 50) -> list[Vehicle]:
    plates_used: set[str] = set()
    vehicles = []
    active_drivers = [d for d in drivers if d.estado == "activo"]

    for _ in range(n):
        placa = _random_plate()
        while placa in plates_used:
            placa = _random_plate()
        plates_used.add(placa)

        tipo = random.choice(TIPOS)
        cap_min, cap_max = TIPO_CAPACIDAD[tipo]
        estado = random.choices(
            ["activo", "en_mantenimiento", "inactivo"],
            weights=[8, 1.5, 0.5],
        )[0]

        vehicle = Vehicle(
            placa                = placa,
            marca                = random.choice(MARCAS),
            modelo               = random.randint(2010, 2024),
            tipo                 = tipo,
            capacidad_ton        = round(random.uniform(cap_min, cap_max), 1),
            conductor_id         = random.choice(active_drivers).id if active_drivers else None,
            ultimo_mantenimiento = _random_date_past(365),
            estado               = estado,
        )
        session.add(vehicle)
        vehicles.append(vehicle)

    session.flush()
    return vehicles


def seed_trips(session, vehicles: list[Vehicle], drivers: list[Driver], n: int = 200):
    active_vehicles = [v for v in vehicles if v.estado == "activo"]
    active_drivers  = [d for d in drivers  if d.estado == "activo"]

    for _ in range(n):
        vehicle = random.choice(active_vehicles)
        driver  = random.choice(active_drivers)
        cap_max = vehicle.capacidad_ton

        salida   = _random_datetime_past(180)
        duration = timedelta(hours=random.randint(2, 72))
        llegada  = salida + duration if random.random() > 0.1 else None
        estado   = "completado" if llegada else random.choice(["en_curso", "cancelado"])

        origen, destino = random.sample(CIUDADES, 2)

        session.add(Trip(
            placa             = vehicle.placa,
            conductor_id      = driver.id,
            origen            = origen,
            destino           = destino,
            fecha_salida      = salida,
            fecha_llegada     = llegada,
            carga_descripcion = random.choice(CARGAS),
            carga_ton         = round(random.uniform(0.5, cap_max), 1),
            estado            = estado,
        ))


def seed_incidents(session, vehicles: list[Vehicle], n: int = 80):
    descripciones = {
        "mecanico":  [
            "Falla en el sistema de frenos detectada durante inspección pre-viaje.",
            "Pinchazo de llanta trasera derecha en vía nacional.",
            "Fuga de aceite en el motor, requiere revisión en taller.",
            "Batería descargada, vehículo inmovilizado en patio.",
            "Falla en el sistema eléctrico del tablero de instrumentos.",
            "Desgaste prematuro de pastillas de freno, requiere cambio inmediato.",
        ],
        "accidente": [
            "Colisión menor con otro vehículo en zona urbana, sin heridos.",
            "Volcamiento parcial de carga por vía en mal estado.",
            "Raspón lateral al maniobrar en muelle de carga.",
            "Impacto con motocicleta en intersección, daños menores.",
        ],
        "multa":     [
            "Comparendo por exceso de velocidad en zona escolar.",
            "Multa por transitar sin el soat vigente.",
            "Infracción por estacionamiento en zona prohibida.",
            "Comparendo por carga sin debida documentación.",
        ],
        "robo":      [
            "Hurto de accesorios del vehículo en parqueadero público.",
            "Intento de robo de carga frustrado por escolta.",
            "Robo de documentos del vehículo.",
        ],
        "otro":      [
            "Demora en entrega por cierre de vía por orden público.",
            "Retención policial por verificación de documentos.",
            "Incidente con cliente en punto de entrega.",
            "Avería de grúa durante operación de carga.",
        ],
    }

    for _ in range(n):
        vehicle  = random.choice(vehicles)
        tipo     = random.choice(TIPOS_NOVEDAD)
        prioridad = random.choices(
            PRIORIDADES, weights=[40, 35, 20, 5]
        )[0]

        session.add(Incident(
            placa       = vehicle.placa,
            tipo        = tipo,
            descripcion = random.choice(descripciones[tipo]),
            prioridad   = prioridad,
            fecha       = _random_datetime_past(90),
            estado      = random.choices(
                ["abierta", "en_proceso", "cerrada"], weights=[3, 2, 5]
            )[0],
            creado_por  = random.choice(["despachador", "conductor", "supervisor", "sistema"]),
        ))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    os.makedirs("data", exist_ok=True)
    create_tables()

    with get_session() as session:
        print("Sembrando conductores...")
        drivers = seed_drivers(session, n=40)

        print("Sembrando vehículos...")
        vehicles = seed_vehicles(session, drivers, n=50)

        print("Sembrando viajes...")
        seed_trips(session, vehicles, drivers, n=200)

        print("Sembrando novedades...")
        seed_incidents(session, vehicles, n=80)

        session.commit()

    print("Base de datos sembrada exitosamente: data/flota.db")


if __name__ == "__main__":
    main()
