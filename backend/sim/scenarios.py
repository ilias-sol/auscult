"""Preset environments."""


def _c(id, type, label, position, **params):
    return {"id": id, "type": type, "label": label, "position": position, "params": params}


def _m(id, label, position):
    return {"id": id, "label": label, "position": position}


def _scenario(id, name, description, components, mics, level_db):
    return {"id": id, "name": name, "description": description, "spec": {
        "name": name, "kind": id, "sample_rate": 32000,
        "components": components, "mics": mics, "ambient": {"level_db": level_db}}}


SCENARIOS: dict[str, dict] = {s["id"]: s for s in [
    _scenario(
        # x: width 0-0.6, y: depth 0 (front) - 1.0 (rear), z: height 0-2.0
        "server_rack", "Server rack A", "42U rack with four front fans, two rear exhaust fans and two power supplies.",
        [
            _c("fan1", "fan", "Front fan 1 (bottom)", [0.3, 0.05, 0.4], rpm=2800, blades=7),
            _c("fan2", "fan", "Front fan 2", [0.3, 0.05, 0.8], rpm=2990, blades=9),
            _c("fan3", "fan", "Front fan 3", [0.3, 0.05, 1.2], rpm=3190, blades=7),
            _c("fan4", "fan", "Front fan 4 (top)", [0.3, 0.05, 1.6], rpm=3400, blades=9),
            _c("fan5", "fan", "Rear exhaust fan left", [0.15, 0.95, 1.5], rpm=2290, blades=7),
            _c("fan6", "fan", "Rear exhaust fan right", [0.45, 0.95, 1.1], rpm=2530, blades=9),
            _c("psu1", "psu", "Power supply 1", [0.15, 0.85, 0.15], load=0.6),
            _c("psu2", "psu", "Power supply 2", [0.45, 0.85, 0.15], load=0.45),
        ],
        [_m("m1", "Mic top front", [0.3, -0.1, 1.9]), _m("m2", "Mic bottom rear", [0.3, 1.1, 0.3])], -50),
    _scenario(
        "pump_station", "Pump station 1", "Two pumps, three pipe sections and a gearbox in a 6 x 4 x 3 m room.",
        [
            _c("pump1", "pump", "Feed pump 1", [1.2, 1.0, 0.5], rpm=1450, vanes=6),
            _c("pump2", "pump", "Feed pump 2", [1.2, 3.0, 0.5], rpm=1610, vanes=7),
            _c("pipe1", "pipe", "Suction pipe", [0.4, 2.0, 0.8], flow=1.0),
            _c("pipe2", "pipe", "Discharge pipe", [3.0, 1.2, 1.8], flow=1.1),
            _c("pipe3", "pipe", "Return pipe", [5.0, 3.2, 2.2], flow=0.9),
            _c("gearbox1", "gearbox", "Drive gearbox", [4.4, 1.6, 0.6], rpm=1800, teeth=23),
        ],
        [_m("m1", "Mic pump side", [1.6, 2.0, 1.5]), _m("m2", "Mic gearbox side", [4.2, 2.2, 1.5])], -50),
    _scenario(
        # x: along the track, y: across, z: above the rail
        "rail_bogie", "Rail bogie 2", "Bogie at 80 km/h with four wheels and two axle gearboxes, recorded under the car.",
        [
            _c("wheel1", "wheel", "Front left wheel", [0.0, 0.0, 0.46], speed_kmh=80, diameter_m=0.92),
            _c("wheel2", "wheel", "Front right wheel", [0.0, 1.5, 0.46], speed_kmh=80, diameter_m=0.90),
            _c("wheel3", "wheel", "Rear left wheel", [2.5, 0.0, 0.46], speed_kmh=80, diameter_m=0.88),
            _c("wheel4", "wheel", "Rear right wheel", [2.5, 1.5, 0.46], speed_kmh=80, diameter_m=0.86),
            _c("gearbox1", "gearbox", "Front axle gearbox", [0.3, 0.6, 0.5], rpm=1780, teeth=23),
            _c("gearbox2", "gearbox", "Rear axle gearbox", [2.2, 0.9, 0.5], rpm=2050, teeth=27),
        ],
        [_m("m1", "Mic front under car", [0.5, 0.75, 1.0]), _m("m2", "Mic rear under car", [2.0, 0.75, 1.0])], -40),
]}
