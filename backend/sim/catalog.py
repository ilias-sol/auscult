"""Component types: default parameters, possible faults and available controls."""

CATALOG: dict[str, dict] = {
    "fan": {
        "description": "Axial fan: blade-pass tone (blades x rotation frequency) with harmonics plus broadband airflow noise.",
        "params": {"rpm": 3000, "blades": 7},
        "faults": {
            "bearing_wear": "Outer-race defect: impacts at 3.57x rotation frequency ringing a ~3.5 kHz resonance.",
            "imbalance": "Rotor imbalance: raised 1x rotation tone and blade-pass amplitude modulated at 1x.",
            "blade_damage": "Damaged blade: one tick per revolution plus 1x/2x rotation tones.",
            "loose_mount": "Loose mounting: intermittent broadband rattle impacts.",
        },
        "controls": ["on", "speed"],
    },
    "pump": {
        "description": "Centrifugal pump: vane-pass tone with harmonics, motor hum at 2x mains, flow noise.",
        "params": {"rpm": 1450, "vanes": 6, "mains_hz": 50},
        "faults": {
            "cavitation": "Collapsing vapour bubbles: random broadband crackle above 2 kHz.",
            "bearing_wear": "Outer-race defect: impacts at 3.05x rotation frequency ringing a ~2.8 kHz resonance.",
            "impeller_damage": "Damaged impeller: 1x rotation tone and vane-pass modulated at 1x.",
        },
        "controls": ["on", "speed"],
    },
    "psu": {
        "description": "Power supply: hum at 2x mains with harmonics plus quiet cooling noise; level follows load.",
        "params": {"mains_hz": 50, "load": 0.6},
        "faults": {
            "coil_whine": "Vibrating inductor: narrow 9-12 kHz tone whose frequency follows load.",
            "capacitor_aging": "Degraded capacitors: 2x mains ripple harmonics grow, the 3rd (300 Hz at 50 Hz mains) most.",
            "arcing": "Electrical arcing: sparse, sharp broadband crackles.",
        },
        "controls": ["on", "load"],
    },
    "pipe": {
        "description": "Pipe section: low-frequency turbulent flow noise (50-800 Hz) scaling with flow.",
        "params": {"flow": 1.0},
        "faults": {
            "leak": "Pressurised leak: steady faint hiss at 2-7 kHz.",
            "water_hammer": "Pressure surges: periodic low thumps at ~0.7 Hz.",
        },
        "controls": ["on", "speed"],
    },
    "gearbox": {
        "description": "Gearbox: gear-mesh tone (teeth x rotation frequency) with harmonics plus casing noise.",
        "params": {"rpm": 1800, "teeth": 23},
        "faults": {
            "tooth_wear": "Worn teeth: sidebands around gear mesh spaced at the rotation frequency.",
            "bearing_wear": "Outer-race defect: impacts at 4.1x rotation frequency ringing a ~4.5 kHz resonance.",
        },
        "controls": ["on", "speed"],
    },
    "wheel": {
        "description": "Rail wheel: broadband rolling noise (200-2000 Hz), optional rail-joint clicks (rail_joint_m > 0).",
        "params": {"speed_kmh": 80, "diameter_m": 0.92, "rail_joint_m": 0},
        "faults": {
            "flat_spot": "Flat spot on the tread: one impact per wheel revolution.",
            "bearing_wear": "Outer-race defect: impacts at 7.2x rotation frequency ringing a ~3 kHz resonance.",
        },
        "controls": ["on", "speed"],
    },
}
