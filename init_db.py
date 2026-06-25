"""Seed the SQLite database with the council models from models_config.

Safe to re-run: existing rows are upserted, so it picks up registry changes
(new model IDs, avatars) without clobbering user-edited prompts only if you
choose to skip those — here we (re)seed prompts to the registry defaults.
"""

from database import db
from models_config import MODELS


def init_database():
    for name, cfg in MODELS.items():
        db.upsert_model(name, {
            "provider": cfg["provider"],
            "model_id": cfg["model_id"],
            "avatar": cfg["avatar"],
            "system_prompt": cfg["default_prompt"],
            "is_active": 1,
        })
    print(f"Database initialized with {len(MODELS)} models: {', '.join(MODELS)}")


if __name__ == '__main__':
    init_database()
